"""Run one PanCode turn on a manuscript workspace and stream its events.

A turn is ``pancode run --output-format stream-json`` in the workspace: either the
main agent in change mode, or one writing agent (a PanWrite recipe such as
``panwrite-section-writer``) dispatched with ``--agent``. Every stdout line is a
schema v3 frame: ``session``, the engine's event frames, then ``run_end``.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

EventCallback = Callable[[dict[str, Any]], Awaitable[None]]
StartCallback = Callable[[int], Awaitable[None]]
_LOCAL_TOOLS = "read,grep,find,ls,write,edit"
# run_end outcomes in Write's vocabulary; failed and timed_out keep their names.
_OUTCOMES = {"succeeded": "completed", "canceled": "cancelled"}
# Names the turn and its workspace in the environment of PanCode and every worker it starts.
_TURN_MARKER = "PROTONEO_WRITE_TURN"


@dataclass(frozen=True)
class AgentRunResult:
    exit_code: int
    session_id: str | None
    outcome: str | None
    error: str | None


def _marker(turn_id: str, cwd: Path) -> str:
    return f"{turn_id} {cwd.resolve()}"


def turn_env(turn_id: str, cwd: Path) -> dict[str, str]:
    """The server's environment plus the marker that names the turn and its workspace."""
    return {**os.environ, _TURN_MARKER: _marker(turn_id, cwd)}


def _marked_groups(marker: str) -> set[int]:
    """Process groups led by a process carrying the marker: PanCode's and each detached worker's.

    PanCode retitles its process, so argv cannot identify it; the environment every descendant
    inherits can. A zombie has no environment left, so an exited process never matches.
    """
    wanted = f"{_TURN_MARKER}={marker}".encode()
    groups = set()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            pid = int(entry.name)
            if wanted in (entry / "environ").read_bytes().split(b"\0") and os.getpgid(pid) == pid:
                groups.add(pid)
        except OSError:
            continue
    return groups


def _signal(groups: set[int], sig: signal.Signals) -> None:
    for group in groups:
        try:
            os.killpg(group, sig)
        except ProcessLookupError:
            pass


async def _stop_marked(marker: str) -> bool:
    """SIGTERM every group the marker leads, SIGKILL any left after 5 s; whether any was running."""
    groups = _marked_groups(marker)
    _signal(groups, signal.SIGTERM)
    for _ in range(50):
        if not _marked_groups(marker):
            return bool(groups)
        await asyncio.sleep(0.1)
    _signal(_marked_groups(marker), signal.SIGKILL)
    return bool(groups)


async def _stop(process: asyncio.subprocess.Process, marker: str) -> None:
    await _stop_marked(marker)
    if process.returncode is None:
        process.kill()
    await process.wait()


async def terminate_orphan(turn_id: str, cwd: Path) -> bool:
    """Stop a PanCode turn, and its workers, still running from a server that exited mid-turn."""
    return await _stop_marked(_marker(turn_id, cwd))


def _run_end(frame: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    """The session or run id, Write outcome and error text a run_end frame reports."""
    run_id = frame.get("sessionId") or frame.get("runId")
    outcome = frame.get("outcome")
    causes = [
        cause.get("message") or cause.get("code")
        for cause in frame.get("causes") or [] if isinstance(cause, dict)
    ]
    return (
        run_id if isinstance(run_id, str) else None,
        _OUTCOMES.get(outcome, outcome) if isinstance(outcome, str) else None,
        "; ".join(str(c) for c in causes if c) or None,
    )


class AgentRunner:
    def __init__(self, executable: str = "pancode") -> None:
        self.executable = executable

    def command(
        self, cwd: Path, task: str, *, session_id: str | None, connection: str | None,
        model: str | None, writer: str | None, autonomy: str, timeout: int,
    ) -> list[str]:
        args = [
            self.executable, "run", "--cwd", str(cwd), "--output-format", "stream-json",
            "--timeout", f"{timeout}s",
        ]
        if writer is not None:
            # A dispatched recipe brings its own tools and turn contract.
            args += ["--agent", writer]
        else:
            args += [
                "--autonomy", autonomy, "--turn-mode", "change", "--no-delegate",
                "--no-skills", "--allow-tools", _LOCAL_TOOLS, "--on-permission", "deny",
            ]
            if session_id is not None:
                args += ["--resume", session_id]
        # Both modes pin the route preflight judged, so a writer cannot fall back
        # to the fleet default model on another locality.
        if connection is not None:
            args += ["--connection", connection]
        if model is not None:
            args += ["--model", model]
        return [*args, "--", task]

    async def run_turn(
        self, cwd: Path, task: str, *, turn_id: str, session_id: str | None = None,
        target_id: str | None = None, model_id: str | None = None,
        writer: str | None = None, autonomy: str = "yolo", timeout: int = 300,
        on_event: EventCallback | None = None,
        on_start: StartCallback | None = None,
    ) -> AgentRunResult:
        args = self.command(
            cwd, task, session_id=session_id, connection=target_id, model=model_id,
            writer=writer, autonomy=autonomy, timeout=timeout,
        )
        try:
            process = await asyncio.create_subprocess_exec(
                *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                start_new_session=True, limit=4 * 1024 * 1024, env=turn_env(turn_id, cwd),
            )
        except FileNotFoundError as exc:
            return AgentRunResult(127, None, "failed", str(exc))
        if on_start is not None:
            try:
                await on_start(process.pid)
            except BaseException:
                await _stop(process, _marker(turn_id, cwd))
                raise
        assert process.stdout is not None and process.stderr is not None
        stdout, stderr = process.stdout, process.stderr
        ended: tuple[str | None, str | None, str | None] = (None, None, None)

        async def read_stdout() -> None:
            nonlocal ended
            while line := await stdout.readline():
                try:
                    event = json.loads(line)
                except (ValueError, UnicodeDecodeError):
                    event = {"type": "output", "text": line.decode("utf-8", "replace").strip()}
                if not isinstance(event, dict):
                    event = {"type": "output", "value": event}
                if event.get("type") == "run_end":
                    ended = _run_end(event)
                if on_event is not None:
                    await on_event(event)

        async def read_stderr() -> str:
            tail = bytearray()
            while chunk := await stderr.read(4096):
                tail.extend(chunk)
                if len(tail) > 8192:
                    del tail[:-8192]
            return tail.decode("utf-8", "replace").strip()

        stderr_task = asyncio.create_task(read_stderr())
        try:
            await asyncio.wait_for(read_stdout(), timeout=timeout + 5)
            code = await asyncio.wait_for(process.wait(), timeout=5)
            stderr_text = await stderr_task
        except BaseException:
            await _stop(process, _marker(turn_id, cwd))
            await stderr_task
            raise
        run_id, outcome, causes = ended
        if code == 124:
            outcome = "timed_out"
        error = (causes or stderr_text or None) if code else None
        return AgentRunResult(code, run_id, outcome, error)
