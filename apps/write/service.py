"""Server owned Write turns, cancellation, and durable event replay."""

from __future__ import annotations

import asyncio
from pathlib import Path

from apps.write.agent import AgentRunner, terminate_orphan
from apps.write.errors import StaleManuscript
from apps.write.models import Session, Turn, WriteStatus
from apps.write.preflight import AgentPreflight
from apps.write.store import WriteStore
from apps.write.workspace import (
    changed_files,
    diff,
    file_sha256,
    snapshot,
    validate_workspace,
)
from protoneo.sdk import Conflict, KernelContext, ValidationFailed


class WriteService:
    def __init__(
        self, ctx: KernelContext, runner: AgentRunner | None = None,
        preflight: AgentPreflight | None = None,
    ) -> None:
        self.ctx = ctx
        self.store = WriteStore(ctx)
        self.runner = runner or AgentRunner()
        self.preflight = preflight or AgentPreflight()
        self.tasks: dict[str, asyncio.Task[None]] = {}

    async def startup(self) -> None:
        for turn_id, pid, workspace in await self.store.recover():
            if pid is not None:
                await terminate_orphan(pid, Path(workspace))
            await self.store.fail_interrupted(turn_id)

    async def close(self) -> None:
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def create_session(
        self, workspace_path: str, active_file: str, origin_review_run_id: str | None
    ) -> Session:
        cwd, target = validate_workspace(workspace_path, active_file)
        await asyncio.to_thread(snapshot, cwd)
        if origin_review_run_id is not None:
            run = await self.ctx.store.runs.get(origin_review_run_id)
            if run is None or run.app != "review":
                raise ValidationFailed("origin_review_run_id must name a Review run")
        return await self.store.create_session(
            str(cwd), str(target.relative_to(cwd)), origin_review_run_id
        )

    async def submit(
        self, session_id: str, prompt: str, weakness_ids: list[str] | None = None,
        expected_file_sha256: str | None = None, writer: str | None = None,
    ) -> Turn:
        session = await self.store.session(session_id)
        cwd, target = validate_workspace(session.workspace_path, session.active_file)
        await asyncio.to_thread(snapshot, cwd)
        existing = await self.store.turns(session_id)
        if any(turn.status in ("pending", "running") for turn in existing):
            raise Conflict("a Write turn is already running in this session")
        if not prompt.strip():
            raise ValidationFailed("task cannot be empty")
        if (
            expected_file_sha256
            and await asyncio.to_thread(file_sha256, target) != expected_file_sha256
        ):
            raise StaleManuscript("the selected file changed after handoff preview")
        selection = await self.preflight.resolve(self.ctx, cwd, writer)
        if (
            expected_file_sha256
            and await asyncio.to_thread(file_sha256, target) != expected_file_sha256
        ):
            raise StaleManuscript("the selected file changed during launch preflight")
        turn = await self.store.create_turn(
            session_id, prompt, weakness_ids or [], selection, expected_file_sha256
        )
        task = asyncio.create_task(self._run(session, turn), name=f"write:{turn.turn_id}")
        self.tasks[turn.turn_id] = task
        task.add_done_callback(lambda _: self.tasks.pop(turn.turn_id, None))
        return turn

    async def cancel(self, turn_id: str) -> Turn:
        turn = await self.store.turn(turn_id)
        if turn.status in ("completed", "failed", "cancelled"):
            return turn
        task = self.tasks.get(turn_id)
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if await self.store.update_turn(turn_id, "cancelled", outcome="cancelled"):
            await self.store.event(turn_id, {
                "type": "write_status", "status": "cancelled",
            })
        return await self.store.turn(turn_id)

    async def _run(self, session: Session, turn: Turn) -> None:
        cwd = Path(session.workspace_path)
        before: dict[str, str] = {}
        agent_id: str | None = None
        try:
            before = await asyncio.to_thread(snapshot, cwd)
            if turn.expected_file_sha256 is not None:
                active = cwd / session.active_file
                if await asyncio.to_thread(file_sha256, active) != turn.expected_file_sha256:
                    raise StaleManuscript("the selected file changed before the agent started")
            await self.store.update_turn(turn.turn_id, "running")
            await self.store.event(turn.turn_id, {"type": "write_status", "status": "running"})

            async def on_event(body: dict[str, object]) -> None:
                nonlocal agent_id
                frame_id = body.get("id")
                main = turn.writer is None
                if body.get("type") == "session" and main and isinstance(frame_id, str):
                    # Record it now so a cancelled main-agent turn still leaves a resumable session.
                    agent_id = frame_id
                    await self.store.set_agent_session(session.session_id, frame_id)
                await self.store.event(turn.turn_id, body)

            async def on_start(pid: int) -> None:
                if not await self.store.set_process_pid(turn.turn_id, pid):
                    raise asyncio.CancelledError()

            result = await self.runner.run_turn(
                cwd, turn.task_prompt, session_id=session.agent_session_id,
                target_id=turn.agent_target_id, model_id=turn.agent_model_id,
                writer=turn.writer, on_event=on_event, on_start=on_start,
            )
            after = await asyncio.to_thread(snapshot, cwd)
            changes = diff(before, after)
            status: WriteStatus = (
                "completed" if result.exit_code == 0
                and result.outcome not in ("failed", "timed_out", "cancelled") else "failed"
            )
            outcome = result.outcome or ("completed" if status == "completed" else "failed")
            agent_id = result.session_id or agent_id
            changed = await self.store.update_turn(
                turn.turn_id, status, exit_code=result.exit_code, outcome=outcome,
                agent_session_id=agent_id, diff_text=changes,
                changed_files=changed_files(before, after), error=result.error,
            )
            if changed:
                await self.store.event(turn.turn_id, {
                    "type": "write_status", "status": status, "outcome": outcome,
                    "exit_code": result.exit_code, "diff_available": bool(changes),
                })
        except asyncio.CancelledError:
            changes, files = await self._best_effort_changes(cwd, before)
            changed = await self.store.update_turn(
                turn.turn_id, "cancelled", outcome="cancelled", agent_session_id=agent_id,
                diff_text=changes, changed_files=files,
            )
            if changed:
                await self.store.event(turn.turn_id, {
                    "type": "write_status", "status": "cancelled",
                })
            raise
        except Exception as exc:
            changes, files = await self._best_effort_changes(cwd, before)
            changed = await self.store.update_turn(
                turn.turn_id, "failed", outcome="failed", agent_session_id=agent_id,
                diff_text=changes, changed_files=files, error=str(exc),
            )
            if changed:
                await self.store.event(turn.turn_id, {
                    "type": "write_status", "status": "failed", "error": str(exc),
                })

    async def _best_effort_changes(
        self, cwd: Path, before: dict[str, str]
    ) -> tuple[str, list[str]]:
        try:
            if before:
                after = await asyncio.to_thread(snapshot, cwd)
                return diff(before, after), changed_files(before, after)
        except Exception:
            pass
        return "", []
