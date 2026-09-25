"""Write API lifecycle with an isolated fake runner; no model or network use."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.write.bridge import Weakness, build_task
from apps.write.agent import AgentRunResult
from apps.write.manifest import WriteApp
from apps.write.preflight import AgentSelection
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context

PREFIX = "/api/v1/apps/write"


class FakeRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, str, str | None]] = []

    async def run_turn(
        self, cwd: Path, task: str, *, session_id: str | None = None,
        on_event: Any = None, **_: Any,
    ) -> AgentRunResult:
        self.calls.append((cwd, task, session_id))
        await on_event({"type": "session", "id": "agent-test"})
        await on_event({"type": "tool_execution_start", "toolName": "write"})
        target = cwd / "paper.md"
        target.write_text(target.read_text() + "\nRevised evaluation.\n")
        return AgentRunResult(0, "agent-test", "completed", None)


class BlockingRunner:
    def __init__(self) -> None:
        self.started = asyncio.Event()

    async def run_turn(self, cwd: Path, task: str, **_: Any) -> AgentRunResult:
        self.started.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")


class FakePreflight:
    async def resolve(self, ctx: Any, cwd: Path) -> AgentSelection:
        return AgentSelection("local", "local/model", "local")


@pytest.mark.asyncio
async def test_session_turn_stream_diff_and_resume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PROTONEO_LINEUP", raising=False)
    monkeypatch.setenv("PROTONEO_WRITE_ROOTS", str(tmp_path))
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    (manuscript / "paper.md").write_text("# Paper\n\nEvaluation.")
    write = WriteApp()
    ctx = await build_context(
        tmp_path, ScriptedLLM(), manifests=[write.manifest()], db_path=tmp_path / "test.db"
    )
    runner = FakeRunner()
    write.service(ctx).runner = runner  # type: ignore[assignment]
    write.service(ctx).preflight = FakePreflight()  # type: ignore[assignment]
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:
                created = await client.post(f"{PREFIX}/sessions", json={
                    "workspace_path": str(manuscript), "active_file": "paper.md",
                })
                assert created.status_code == 201, created.text
                session_id = created.json()["session_id"]
                made = await client.post(f"{PREFIX}/turns", json={
                    "session_id": session_id, "task": "Improve the evaluation",
                })
                assert made.status_code == 202, made.text
                turn_id = made.json()["turn_id"]
                async with asyncio.timeout(3):
                    while (
                        await client.get(f"{PREFIX}/turns/{turn_id}")
                    ).json()["status"] != "completed":
                        await asyncio.sleep(0.01)
                turn = (await client.get(f"{PREFIX}/turns/{turn_id}")).json()
                assert "+Revised evaluation." in turn["diff_text"]
                assert turn["changed_files"] == ["paper.md"]
                events = (await client.get(f"{PREFIX}/turns/{turn_id}/events")).json()
                assert [e["body"]["type"] for e in events] == [
                    "write_status", "session", "tool_execution_start", "write_status",
                ]
                stream = await client.get(f"{PREFIX}/turns/{turn_id}/stream")
                assert "event: end" in stream.text
                assert "agent-test" in stream.text
                again = await client.post(f"{PREFIX}/turns", json={
                    "session_id": session_id, "task": "One more pass",
                })
                assert again.status_code == 202
                async with asyncio.timeout(3):
                    while (await client.get(
                        f"{PREFIX}/turns/{again.json()['turn_id']}"
                    )).json()["status"] != "completed":
                        await asyncio.sleep(0.01)
                blocking = BlockingRunner()
                write.service(ctx).runner = blocking  # type: ignore[assignment]
                third = await client.post(f"{PREFIX}/turns", json={
                    "session_id": session_id, "task": "A slow pass",
                })
                assert third.status_code == 202
                await asyncio.wait_for(blocking.started.wait(), 3)
                cancelled = await client.post(
                    f"{PREFIX}/turns/{third.json()['turn_id']}/cancel"
                )
                assert cancelled.status_code == 200
                assert cancelled.json()["status"] == "cancelled"
    finally:
        await ctx.close()
    assert runner.calls[1][2] == "agent-test"


def test_review_handoff_is_scoped_and_preserves_evidence() -> None:
    available = [Weakness(
        event_id="e7", text="Evaluation lacks variance.", severity="major",
        target_section="Evaluation", verification="verified", quotes=["single run"],
        suggested_actions=["Report variance across runs."],
    )]
    prompt = build_task("run_1", "paper.md", available, ["e7"])
    assert 'e7: "Evaluation lacks variance."' in prompt
    assert 'Verified source quote: "single run"' in prompt
    assert "Report variance across runs." in prompt
    assert "Do not invent results" in prompt
