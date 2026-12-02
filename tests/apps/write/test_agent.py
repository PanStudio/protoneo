"""Exercise the actual subprocess and process-group cleanup with a fake CLI."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.write.agent import AgentRunner
from apps.write.errors import AgentUnavailable
from apps.write.preflight import AgentPreflight, AgentSelection
from protoneo.sdk import ValidationFailed


def fake_pancode(tmp_path: Path, body: str) -> Path:
    executable = tmp_path / "fake-pancode"
    executable.write_text("#!/usr/bin/env python3\nimport json, sys\n" + body)
    executable.chmod(0o755)
    return executable


@pytest.mark.asyncio
async def test_streams_frames_and_reads_run_end(tmp_path: Path) -> None:
    executable = fake_pancode(tmp_path, (
        "print(json.dumps({'type': 'session', 'schemaVersion': 3}), flush=True)\n"
        "print(json.dumps({'type': 'args', 'argv': sys.argv[1:]}), flush=True)\n"
        "print(json.dumps({'type': 'run_end', 'schemaVersion': 3, 'sessionId': 's-42',"
        " 'outcome': 'failed', 'causes': [{'code': 'x', 'message': 'model refused'}]}))\n"
        "sys.exit(1)\n"
    ))
    events: list[dict[str, object]] = []
    started: list[int] = []

    async def on_event(event: dict[str, object]) -> None:
        events.append(event)

    async def on_start(pid: int) -> None:
        started.append(pid)

    result = await AgentRunner(str(executable)).run_turn(
        tmp_path, "fix the paper", turn_id="wt_1", session_id="previous", target_id="lab",
        model_id="lab/m", on_event=on_event, on_start=on_start,
    )
    assert len(started) == 1 and started[0] > 0
    assert (result.exit_code, result.session_id, result.outcome) == (1, "s-42", "failed")
    assert result.error == "model refused"
    assert [event["type"] for event in events] == ["session", "args", "run_end"]
    argv = events[1]["argv"]
    assert isinstance(argv, list)
    assert argv[:5] == ["run", "--cwd", str(tmp_path), "--output-format", "stream-json"]
    assert "--turn-mode" in argv and "--no-delegate" in argv and "--no-skills" in argv
    assert argv[argv.index("--allow-tools") + 1] == "read,grep,find,ls,write,edit"
    assert argv[argv.index("--resume") + 1] == "previous"
    assert argv[argv.index("--connection") + 1] == "lab"
    assert argv[-2:] == ["--", "fix the paper"]


def test_a_writer_is_dispatched_with_its_own_contract(tmp_path: Path) -> None:
    argv = AgentRunner("pancode").command(
        tmp_path, "-revise", session_id="previous", connection="lab", model="lab/m",
        writer="panwrite-section-writer", autonomy="yolo", timeout=60,
    )
    assert argv[argv.index("--agent") + 1] == "panwrite-section-writer"
    assert "--turn-mode" not in argv and "--resume" not in argv
    assert argv[argv.index("--connection") + 1] == "lab"
    assert argv[argv.index("--model") + 1] == "lab/m"
    assert argv[-2:] == ["--", "-revise"]


@pytest.mark.asyncio
async def test_a_succeeded_run_completes_with_its_run_id(tmp_path: Path) -> None:
    executable = fake_pancode(tmp_path, (
        "print(json.dumps({'type': 'run_end', 'mode': 'agent', 'runId': 'r-7',"
        " 'outcome': 'succeeded', 'causes': []}))\n"
    ))
    result = await AgentRunner(str(executable)).run_turn(tmp_path, "fix", turn_id="wt_1")
    assert (result.exit_code, result.session_id, result.outcome, result.error) == (
        0, "r-7", "completed", None,
    )


@pytest.mark.asyncio
async def test_cancel_terminates_child(tmp_path: Path) -> None:
    executable = fake_pancode(tmp_path, (
        "import time\n"
        "print(json.dumps({'type': 'session', 'schemaVersion': 3}), flush=True)\n"
        "time.sleep(60)\n"
    ))
    started = asyncio.Event()

    async def on_event(event: dict[str, object]) -> None:
        if event.get("type") == "session":
            started.set()

    task = asyncio.create_task(
        AgentRunner(str(executable)).run_turn(tmp_path, "fix", turn_id="wt_1", on_event=on_event)
    )
    await asyncio.wait_for(started.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 7)


@pytest.mark.asyncio
async def test_watchdog_terminates_stalled_child(tmp_path: Path) -> None:
    executable = fake_pancode(tmp_path, "import time\ntime.sleep(60)\n")
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(
            AgentRunner(str(executable)).run_turn(tmp_path, "fix", turn_id="wt_1", timeout=1), 7
        )


@pytest.mark.asyncio
async def test_preflight_pins_route_locality_and_local_writers(tmp_path: Path) -> None:
    executable = fake_pancode(tmp_path, (
        "args = sys.argv[1:]\n"
        "if args[0] == 'run':\n"
        "    print(json.dumps({'plan': {'route': {'connection': 'lab', 'model': 'lab/m'}}}))\n"
        "elif args[0] == 'connections':\n"
        "    print(json.dumps({'connections': [{'tier': 'local', 'runtime': {'kind': 'http'},"
        " 'connection': {'id': 'lab', 'url': 'http://127.0.0.1:1234/v1'}}]}))\n"
        "else:\n"
        "    print(json.dumps([\n"
        "        {'id': 'panwrite-section-writer', 'name': 'Section Writer',"
        " 'capabilityClass': 'workspace-edit', 'toolRequirements': {'required': ['read',"
        " {'anyOf': ['write', 'edit']}], 'optional': ['grep', 'limitation']}},\n"
        "        {'id': 'coder', 'capabilityClass': 'workspace-edit', 'toolRequirements':"
        " {'required': ['read', {'anyOf': ['write', 'edit']}], 'optional': ['bash']}},\n"
        "        {'id': 'fetcher', 'capabilityClass': 'workspace-edit', 'toolRequirements':"
        " {'required': ['read', {'anyOf': ['edit', 'web_fetch']}]}},\n"
        "        {'id': 'reviewer', 'capabilityClass': 'read-only'}]))\n"
    ))
    preflight = AgentPreflight(str(executable))
    ctx = SimpleNamespace(lineup=None)
    selection = await preflight.resolve(ctx, tmp_path)  # type: ignore[arg-type]
    assert selection == AgentSelection("lab", "lab/m", "local", "panwrite-section-writer")
    found, default = await preflight.writers(tmp_path)
    assert [w.id for w in found] == [default] == ["panwrite-section-writer"]
    for refused in ("reviewer", "coder", "fetcher"):
        with pytest.raises(ValidationFailed):
            await preflight.resolve(ctx, tmp_path, refused)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_preflight_reports_the_tail_of_pancode_stderr(tmp_path: Path) -> None:
    executable = fake_pancode(tmp_path, "sys.stderr.write('x' * 900 + 'no route')\nsys.exit(2)\n")
    with pytest.raises(AgentUnavailable, match=r"^pancode agents failed: x{392}no route$"):
        await AgentPreflight(str(executable)).writers(tmp_path)
