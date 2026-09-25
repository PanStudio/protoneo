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


class AgentRunner:
    def __init__(self, executable: str = "coding-agent") -> None:
        self.executable = executable

    async def run_turn(
        self, cwd: Path, task: str, *, session_id: str | None = None,
        target_id: str | None = None, model_id: str | None = None,
        autonomy: str = "yolo", timeout: int = 300,
        on_event: EventCallback | None = None,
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
