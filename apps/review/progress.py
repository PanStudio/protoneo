"""Progress lines on stderr as run events commit.

The kernel calls the listener synchronously after each commit, so the
listener only queues the event; a printer task looks up the turn and ledger
rows it needs and writes one line per step, turn and stop.
"""

from __future__ import annotations

import asyncio
import sys
import time
from typing import TextIO

from protoneo.sdk import EventRow, KernelContext, RunSpec, TurnRow

__all__ = ["Progress"]


class Progress:
    def __init__(self, ctx: KernelContext, stream: TextIO | None = None) -> None:
        self.ctx = ctx
        self.stream = stream or sys.stderr
        self.run_id: str | None = None
        self._queue: asyncio.Queue[EventRow] = asyncio.Queue()
        self._roles: dict[str, dict[str, str]] = {}
        self._started = time.monotonic()
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self.ctx.events.add_listener(self.listener)
        self._task = asyncio.create_task(self._drain(), name="review-progress")

    def listener(self, row: EventRow) -> None:
        self.run_id = row.run_id
        self._queue.put_nowait(row)

    def say(self, text: str) -> None:
        print(f"[{time.monotonic() - self._started:7.1f}s] {text}", file=self.stream, flush=True)

    async def close(self) -> None:
        self.ctx.events.remove_listener(self.listener)
        if self._task is None:
            return
        try:
            async with asyncio.timeout(10):
                await self._queue.join()
        except TimeoutError:
            pass
        self._task.cancel()

    async def _drain(self) -> None:
        while True:
            row = await self._queue.get()
            try:
                await self._handle(row)
            except Exception as exc:  # noqa: BLE001  (progress must never stop a run)
                self.say(f"progress error on {row.type}: {exc}")
            finally:
                self._queue.task_done()

    async def _role(self, run_id: str, participant_id: str) -> str:
        if run_id not in self._roles:
            run = await self.ctx.store.runs.get(run_id)
            spec = RunSpec.model_validate(run.spec) if run is not None else None
            parts = spec.participants if spec is not None else []
            self._roles[run_id] = {p.participant_id: p.tags.get("role_id", p.role) for p in parts}
        return self._roles[run_id].get(participant_id, participant_id)

    async def _handle(self, row: EventRow) -> None:
        data, kind = row.data, row.type
        if kind == "run_created":
            self.say(f"run {row.run_id} created")
        elif kind in ("run_started", "run_resumed"):
            self.say(f"run {row.run_id} {kind.removeprefix('run_')}")
        elif kind == "step_started":
            await self._step(row)
        elif kind in ("turn_accepted", "turn_failed"):
            await self._turn(row)
        elif kind == "run_stopped":
            detail = f" ({data['detail']})" if data.get("detail") else ""
            self.say(f"run stopped: {data.get('reason')}{detail}")
        elif kind in ("run_completed", "run_failed", "run_cancelled"):
            self.say(f"run {kind.removeprefix('run_')}")
        elif kind == "report_section_done":
            await self._section(row)
        elif kind == "report_completed":
            failed = ", ".join(data.get("failed") or []) or "none"
            self.say(f"report {data.get('template_id')} {data.get('status')}; failed: {failed}")

    async def _step(self, row: EventRow) -> None:
        index = int(row.data["step_index"])
        turns = await self.ctx.store.turns.list_for_run(row.run_id, step_index=index)
        speakers = [await self._role(row.run_id, t.participant_id) for t in turns]
        phase = turns[0].phase if turns else "?"
        rnd = turns[0].round if turns else 0
        self.say(
            f"step {index} {row.data['protocol_path']} phase={phase} round={rnd}: "
            + ", ".join(speakers)
        )

    async def _section(self, row: EventRow) -> None:
        data = row.data
        line = (
            f"report section {data.get('section_id')} {data.get('status')} "
            f"({data.get('verification')})"
        )
        turn_id = data.get("turn_id")
        turn = await self.ctx.store.turns.get(row.run_id, turn_id) if turn_id else None
        self.say(line + (" " + _stats(turn) if turn is not None else ""))

    async def _turn(self, row: EventRow) -> None:
        turn = await self.ctx.store.turns.get(row.run_id, row.data["turn_id"])
        if turn is None:
            return
        role = await self._role(row.run_id, turn.participant_id)
        line = f"turn {turn.status} {role} {turn.kind} {_stats(turn)}"
        if turn.status == "accepted":
            events = [r for r in await self.ctx.store.ledger.read(row.run_id)
                      if r.turn_id == turn.turn_id]  # fmt: skip
            cites = [c for r in events for c in r.citations if c.get("span_id")]
            verified = sum(c.get("status") == "verified" for c in cites)
            line += f" events {len(events)} citations {verified}/{len(cites)} verified"
        else:
            line += f" error {turn.error or '; '.join(turn.violations or [])[:300]}"
        self.say(line)


def _stats(turn: TurnRow) -> str:
    usage = turn.usage or {}
    seconds = (turn.latency_ms or 0) / 1000
    return (
        f"on {turn.model_requested} {seconds:.1f}s tokens {usage.get('prompt_tokens', 0)}/"
        f"{usage.get('completion_tokens', 0)} attempts {turn.attempts}"
    )
