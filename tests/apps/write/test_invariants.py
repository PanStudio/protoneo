"""Failure modes that must not launch or misreport a Write turn."""

from __future__ import annotations

import asyncio
import os
import signal
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.write.agent import AgentRunResult, turn_env
from apps.write.manifest import WriteApp
from apps.write.preflight import AgentPreflight, AgentSelection
from apps.write.service import WriteService
from apps.write.workspace import browse, diff, file_sha256, snapshot, validate_workspace
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context
from protoneo.sdk import Conflict, ValidationFailed

from .test_write_api import BlockingRunner, FakePreflight

PREFIX = "/api/v1/apps/write"


def manuscript(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("PROTONEO_LINEUP", raising=False)
    monkeypatch.setenv("PROTONEO_WRITE_ROOTS", str(tmp_path))
    folder = tmp_path / "paper"
    folder.mkdir()
    (folder / "paper.md").write_text("Draft.\n")
    return folder


async def context(tmp_path: Path) -> tuple[Any, WriteService]:
    app = WriteApp()
    ctx = await build_context(
        tmp_path, ScriptedLLM(), manifests=[app.manifest()], db_path=tmp_path / "test.db"
    )
    service = app.service(ctx)
    service.preflight = FakePreflight()
    return ctx, service


@pytest.mark.asyncio
async def test_missing_agent_is_named_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    ctx, service = await context(tmp_path)
    service.preflight = AgentPreflight(str(tmp_path / "absent-agent"))
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test",
                headers={"Authorization": "Bearer t"},
            ) as client:
                session = await client.post(f"{PREFIX}/sessions", json={
                    "workspace_path": str(folder), "active_file": "paper.md",
                })
                response = await client.post(f"{PREFIX}/turns", json={
                    "session_id": session.json()["session_id"], "task": "Edit",
                })
                assert response.status_code == 503
                assert response.headers["content-type"] == "application/problem+json"
                assert response.json()["type"] == "urn:protoneo:error:write-agent-unavailable"
                turns = await client.get(
                    f"{PREFIX}/sessions/{session.json()['session_id']}/turns"
                )
                assert turns.json() == []
    finally:
        await ctx.close()


@pytest.mark.parametrize("selected", ["../outside.md", "link.md", "nested/paper.md"])
def test_active_file_cannot_escape_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, selected: str
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    (tmp_path / "outside.md").write_text("private")
    (folder / "link.md").symlink_to(tmp_path / "outside.md")
    (folder / "nested").symlink_to(tmp_path)
    with pytest.raises(ValidationFailed):
        validate_workspace(str(folder), selected)
    with pytest.raises(ValidationFailed):
        browse(str(tmp_path.parent))


def test_pdf_only_review_requires_editable_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    (folder / "paper.md").unlink()
    (folder / "paper.pdf").write_bytes(b"%PDF-1.4")
    with pytest.raises(ValidationFailed, match="editable manuscript"):
        validate_workspace(str(folder), "paper.pdf")
    assert browse(str(folder)).files == []


@pytest.mark.parametrize("content", [b"\0binary", b"x" * (8 * 1024 * 1024 + 1)])
def test_snapshot_rejects_binary_and_huge_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: bytes
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    (folder / "paper.md").write_bytes(content)
    with pytest.raises(ValidationFailed):
        snapshot(folder)


def test_snapshot_includes_panwrite_and_legacy_project_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    for marker in (".planning", ".wtfp", ".cache"):
        (folder / marker).mkdir()
        (folder / marker / "state.json").write_text("{}\n")
    files = snapshot(folder)
    assert ".planning/state.json" in files
    assert ".wtfp/state.json" in files
    assert ".cache/state.json" not in files


def test_diff_has_bounded_output() -> None:
    with pytest.raises(ValidationFailed, match="diff exceeds"):
        diff({"paper.md": ("x" * 100 + "\n") * 70_000},
             {"paper.md": ("y" * 100 + "\n") * 70_000})


@pytest.mark.asyncio
async def test_handoff_hash_blocks_a_changed_active_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    ctx, service = await context(tmp_path)
    try:
        session = await service.create_session(str(folder), "paper.md", None)
        expected = file_sha256(folder / "paper.md")
        (folder / "paper.md").write_text("Changed since preview.\n")
        with pytest.raises(Conflict) as error:
            await service.submit(session.session_id, "Revise", expected_file_sha256=expected)
        assert error.value.type_uri == "urn:protoneo:error:write-stale-manuscript"
        assert await service.store.turns(session.session_id) == []
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_one_active_turn_per_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    ctx, service = await context(tmp_path)
    runner = BlockingRunner()
    service.runner = runner
    try:
        session = await service.create_session(str(folder), "paper.md", None)
        first = await service.submit(session.session_id, "First")
        await asyncio.wait_for(runner.started.wait(), 2)
        with pytest.raises(Conflict):
            await service.submit(session.session_id, "Second")
        assert len(await service.store.turns(session.session_id)) == 1
        await service.cancel(first.turn_id)
    finally:
        await ctx.close()


def running(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().split(") ")[1][0] != "Z"
    except OSError:
        return False


@pytest.mark.asyncio
async def test_restart_marks_orphaned_turn_failed_and_replays_terminal_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    ctx, service = await context(tmp_path)
    script = tmp_path / "fake-pancode"
    # Like PanCode, the fake starts a worker in its own process group; the restart must stop both.
    script.write_text(
        "import subprocess, sys, time\n"
        "worker = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],"
        " start_new_session=True, stdout=subprocess.DEVNULL)\n"
        "print(worker.pid, flush=True)\n"
        "time.sleep(60)\n"
    )
    session = await service.create_session(str(folder), "paper.md", None)
    turn = await service.store.create_turn(
        session.session_id, "Revise", [], AgentSelection("local", "model", "local"), None
    )

    async def spawn(turn_id: str) -> tuple[asyncio.subprocess.Process, int]:
        process = await asyncio.create_subprocess_exec(
            sys.executable, str(script), start_new_session=True, env=turn_env(turn_id, folder),
            stdout=asyncio.subprocess.PIPE,
        )
        assert process.stdout is not None
        return process, int(await asyncio.wait_for(process.stdout.readline(), 5))

    process, worker = await spawn(turn.turn_id)
    # Another server's live turn in the same workspace carries its own turn id and must survive.
    other, other_worker = await spawn("wt_other")
    try:
        assert await service.store.update_turn(turn.turn_id, "running")
        assert await service.store.set_process_pid(turn.turn_id, process.pid)
        restarted = WriteService(ctx)
        await restarted.startup()
        assert await asyncio.wait_for(process.wait(), 3) != 0
        assert not running(worker)
        assert other.returncode is None and running(other_worker)
        recovered = await restarted.store.turn(turn.turn_id)
        assert recovered.status == "failed" and recovered.outcome == "interrupted"
        events = await restarted.store.events(turn.turn_id)
        assert events[-1].body["status"] == "failed"
        assert events[-1].body["outcome"] == "interrupted"
        await restarted.startup()
        assert len(await restarted.store.events(turn.turn_id)) == len(events)
    finally:
        for proc, pid in ((process, worker), (other, other_worker)):
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            if running(pid):
                os.kill(pid, signal.SIGKILL)
        await ctx.close()


@pytest.mark.asyncio
async def test_cancel_wins_when_process_has_exited_but_result_is_not_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = manuscript(tmp_path, monkeypatch)
    ctx, service = await context(tmp_path)
    at_completion = asyncio.Event()

    class ExitedRunner:
        async def run_turn(self, cwd: Path, task: str, **_: Any) -> AgentRunResult:
            at_completion.set()
            return AgentRunResult(0, None, "completed", None)

    service.runner = ExitedRunner()  # type: ignore[assignment]
    original = service.store.update_turn
    hold_completion = asyncio.Event()

    async def delayed_update(turn_id: str, status: Any, **kwargs: Any) -> bool:
        if status == "completed":
            await hold_completion.wait()
        return await original(turn_id, status, **kwargs)

    service.store.update_turn = delayed_update  # type: ignore[method-assign]
    try:
        session = await service.create_session(str(folder), "paper.md", None)
        turn = await service.submit(session.session_id, "Revise")
        await asyncio.wait_for(at_completion.wait(), 2)
        cancelled = await service.cancel(turn.turn_id)
        assert cancelled.status == "cancelled"
        assert [e.body["status"] for e in await service.store.events(turn.turn_id)
                if e.body.get("type") == "write_status"] == ["running", "cancelled"]
    finally:
        hold_completion.set()
        await ctx.close()
