"""Exercise the actual subprocess and process-group cleanup with a fake CLI."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from apps.write.agent import AgentRunner


@pytest.mark.asyncio
async def test_streams_session_events_and_exit_code(tmp_path: Path) -> None:
    executable = tmp_path / "fake-agent"
    executable.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "print(json.dumps({'type': 'session', 'id': 'agent-42'}), flush=True)\n"
        "print(json.dumps({'type': 'args', 'argv': sys.argv[1:]}), flush=True)\n"
        "print(json.dumps({'type': 'tool_execution_start', 'toolName': 'write'}), flush=True)\n"
        "sys.exit(3)\n"
    )
    executable.chmod(0o755)
    events: list[dict[str, object]] = []
    started: list[int] = []

    async def on_event(event: dict[str, object]) -> None:
        events.append(event)

    async def on_start(pid: int) -> None:
        started.append(pid)

    result = await AgentRunner(str(executable)).run_turn(
        tmp_path, "fix the paper", session_id="previous", on_event=on_event,
        on_start=on_start,
    )
    assert len(started) == 1 and started[0] > 0
    assert result.exit_code == 3
    assert result.session_id == "agent-42"
    assert [event["type"] for event in events] == [
        "session", "args", "tool_execution_start",
    ]
    argv = events[1]["argv"]
    assert isinstance(argv, list)
    assert argv[:4] == ["run", "--cwd", str(tmp_path), "--autonomy"]
    assert "--json-events" in argv and "full" in argv
    assert "--no-delegate" in argv and "--no-skills" in argv
    assert argv[argv.index("--allow-tools") + 1] == "read,grep,find,ls,code_nav,write,edit"
    assert argv[-3:] == ["--session", "previous", "fix the paper"]


@pytest.mark.asyncio
async def test_cancel_terminates_child(tmp_path: Path) -> None:
    executable = tmp_path / "fake-agent"
    executable.write_text(
        "#!/usr/bin/env python3\n"
        "import json, time\n"
        "print(json.dumps({'type': 'session', 'id': 'agent-43'}), flush=True)\n"
        "time.sleep(60)\n"
    )
    executable.chmod(0o755)
    started = asyncio.Event()

    async def on_event(event: dict[str, object]) -> None:
        if event.get("type") == "session":
            started.set()

    task = asyncio.create_task(
        AgentRunner(str(executable)).run_turn(tmp_path, "fix", on_event=on_event)
    )
    await asyncio.wait_for(started.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 7)


@pytest.mark.asyncio
async def test_watchdog_terminates_stalled_child(tmp_path: Path) -> None:
    executable = tmp_path / "fake-agent"
    executable.write_text(
        "#!/usr/bin/env python3\n"
        "import time\n"
        "time.sleep(60)\n"
    )
    executable.chmod(0o755)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(
            AgentRunner(str(executable)).run_turn(tmp_path, "fix", timeout=1), 7
        )
