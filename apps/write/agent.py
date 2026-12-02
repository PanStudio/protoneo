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
_WORKSPACE_MARKER = "PROTONEO_WRITE_WORKSPACE"


@dataclass(frozen=True)
class AgentRunResult:
    exit_code: int
    session_id: str | None
    outcome: str | None
    error: str | None


async def _stop(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(process.wait(), timeout=5)
    except TimeoutError:
        os.killpg(process.pid, signal.SIGKILL)
        await process.wait()


def turn_env(cwd: Path) -> dict[str, str]:
    """The server's environment plus the marker that names the turn's workspace."""
    return {**os.environ, _WORKSPACE_MARKER: str(cwd.resolve())}


def _is_our_orphan(pid: int, cwd: Path) -> bool:
    # PanCode retitles its process, so its argv cannot identify it; its environment can.
    marker = f"{_WORKSPACE_MARKER}={cwd.resolve()}".encode()
    try:
        environ = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
        return marker in environ and os.getpgid(pid) == pid
    except OSError:
        return False


async def terminate_orphan(pid: int, cwd: Path) -> bool:
    """Stop a PanCode turn still running from a server that exited mid-turn."""
    if not _is_our_orphan(pid, cwd):
        return False
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return False
    for _ in range(10):
        await asyncio.sleep(0.1)
        if not _is_our_orphan(pid, cwd):
            return True
    if _is_our_orphan(pid, cwd):
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    return True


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
        self, cwd: Path, task: str, *, session_id: str | None = None,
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
                start_new_session=True, limit=4 * 1024 * 1024, env=turn_env(cwd),
            )
        except FileNotFoundError as exc:
            return AgentRunResult(127, None, "failed", str(exc))
        if on_start is not None:
            try:
                await on_start(process.pid)
            except BaseException:
                await _stop(process)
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
            await _stop(process)
            await stderr_task
            raise
        run_id, outcome, causes = ended
        if code == 124:
            outcome = "timed_out"
        error = (causes or stderr_text or None) if code else None
        return AgentRunResult(code, run_id, outcome, error)
