"""Supervise one the coding agent headless turn without a shell."""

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
_LOCAL_TOOLS = "read,grep,find,ls,code_nav,write,edit"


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


def _is_our_orphan(pid: int, cwd: Path) -> bool:
    if pid <= 0:
        return False
    try:
        args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        decoded = [arg.decode("utf-8", "replace") for arg in args if arg]
        marker = decoded.index("--cwd")
        return (
            marker > 0 and marker + 1 < len(decoded)
            and Path(decoded[marker + 1]).resolve() == cwd.resolve()
            and any("coding-agent" in arg for arg in decoded[:marker])
            and os.getpgid(pid) == pid
        )
    except (OSError, ValueError):
        return False


async def terminate_orphan(pid: int, cwd: Path) -> bool:
    """Stop a still-running Agent process from a server that exited mid-turn."""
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


class AgentRunner:
    def __init__(self, executable: str = "coding-agent") -> None:
        self.executable = executable

    async def run_turn(
        self, cwd: Path, task: str, *, session_id: str | None = None,
        target_id: str | None = None, model_id: str | None = None,
        autonomy: str = "yolo", timeout: int = 300,
        on_event: EventCallback | None = None,
        on_start: StartCallback | None = None,
    ) -> AgentRunResult:
        args = [
            self.executable, "run", "--cwd", str(cwd), "--autonomy", autonomy,
            "--turn-mode", "change", "--json", "--json-events", "full",
            "--timeout", str(timeout), "--no-delegate", "--no-skills",
            "--allow-tools", _LOCAL_TOOLS,
        ]
        if target_id is not None:
            args += ["--target", target_id]
        if model_id is not None:
            args += ["--model", model_id]
        if session_id is not None:
            args += ["--session", session_id]
        args.append(task)
        try:
            process = await asyncio.create_subprocess_exec(
                *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                start_new_session=True, limit=4 * 1024 * 1024,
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
        agent_session: str | None = None
        outcome: str | None = None
        error: str | None = None

        async def read_stdout() -> None:
            nonlocal agent_session, outcome
            while line := await stdout.readline():
                try:
                    event = json.loads(line)
                except (ValueError, UnicodeDecodeError):
                    event = {"type": "output", "text": line.decode("utf-8", "replace").strip()}
                if not isinstance(event, dict):
                    event = {"type": "output", "value": event}
                if event.get("type") == "session" and isinstance(event.get("id"), str):
                    agent_session = event["id"]
                if event.get("type") == "receipt":
                    receipt = event.get("receipt", event)
                    if isinstance(receipt, dict):
                        outcome = receipt.get("outcome") or receipt.get("status")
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
            await asyncio.wait_for(read_stdout(), timeout=timeout + 2)
            code = await asyncio.wait_for(process.wait(), timeout=5)
            error = await stderr_task or None
        except (TimeoutError, asyncio.CancelledError):
            await _stop(process)
            await stderr_task
            raise
        except BaseException:
            await _stop(process)
            await stderr_task
            raise
        if code == 124:
            outcome = "timed_out"
        return AgentRunResult(code, agent_session, outcome, error if code else None)
