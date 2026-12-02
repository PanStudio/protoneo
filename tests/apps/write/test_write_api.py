"""Write API lifecycle with an isolated fake runner; no model or network use."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.write.agent import AgentRunResult
from apps.write.bridge import Weakness, build_task
from apps.write.manifest import WriteApp
from apps.write.models import WriterView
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

    async def run_turn(self, cwd: Path, task: str, *, on_event: Any, **_: Any) -> AgentRunResult:
        await on_event({"type": "session", "id": "agent-slow"})
        self.started.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")


class FakePreflight:
    async def resolve(self, ctx: Any, cwd: Path, writer: str | None = None) -> AgentSelection:
        return AgentSelection("local", "local/model", "local", writer)

    async def writers(self, cwd: Path) -> tuple[list[WriterView], str]:
        return [WriterView(id="w", name=cwd.name, description="")], "w"


class ReadOnlyRunner:
    async def run_turn(self, cwd: Path, task: str, **_: Any) -> AgentRunResult:
        return AgentRunResult(0, "agent-test", "completed", None)


@asynccontextmanager
async def write_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[httpx.AsyncClient, WriteApp, Any, Path]]:
    """A client on a Write app whose runner is swapped per test; no model or network."""
    monkeypatch.delenv("PROTONEO_LINEUP", raising=False)
    monkeypatch.setenv("PROTONEO_WRITE_ROOTS", str(tmp_path))
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    (manuscript / "paper.md").write_text("# Paper\n\nEvaluation.")
    write = WriteApp()
    ctx = await build_context(
        tmp_path, ScriptedLLM(), manifests=[write.manifest()], db_path=tmp_path / "test.db"
    )
    write.service(ctx).runner = FakeRunner()  # type: ignore[assignment]
    write.service(ctx).preflight = FakePreflight()  # type: ignore[assignment]
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:
                yield client, write, ctx, manuscript
    finally:
        await ctx.close()


async def settled_turn(client: httpx.AsyncClient, session_id: str, task: str) -> dict[str, Any]:
    made = await client.post(f"{PREFIX}/turns", json={"session_id": session_id, "task": task})
    assert made.status_code == 202, made.text
    turn_id = made.json()["turn_id"]
    async with asyncio.timeout(3):
        while (turn := (await client.get(f"{PREFIX}/turns/{turn_id}")).json())["status"] in (
            "pending", "running",
        ):
            await asyncio.sleep(0.01)
    return turn  # type: ignore[no-any-return]


async def new_session(client: httpx.AsyncClient, manuscript: Path) -> str:
    made = await client.post(f"{PREFIX}/sessions", json={
        "workspace_path": str(manuscript), "active_file": "paper.md",
    })
    assert made.status_code == 201, made.text
    return str(made.json()["session_id"])


@pytest.mark.asyncio
async def test_writers_are_listed_in_the_session_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with write_client(tmp_path, monkeypatch) as (client, _, _, manuscript):
        session_id = await new_session(client, manuscript)
        listed = await client.get(f"{PREFIX}/sessions/{session_id}/writers")
        assert listed.json() == {
            "writers": [{"id": "w", "name": "manuscript", "description": ""}], "default": "w",
        }


@pytest.mark.asyncio
async def test_verdict_keeps_sets_aside_and_takes_back_an_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with write_client(tmp_path, monkeypatch) as (client, write, ctx, manuscript):
        session_id = await new_session(client, manuscript)
        edit = await settled_turn(client, session_id, "Improve the evaluation")
        assert edit["changed_files"] == ["paper.md"] and edit["verdict"] is None

        url = f"{PREFIX}/turns/{edit['turn_id']}/verdict"
        kept = await client.put(url, json={"verdict": "kept"})
        assert kept.status_code == 200, kept.text
        assert kept.json()["verdict"] == "kept" and kept.json()["verdict_at"]
        aside = (await client.put(url, json={"verdict": "set_aside"})).json()
        assert aside["verdict"] == "set_aside"
        assert (await client.get(f"{PREFIX}/turns/{edit['turn_id']}")).json()["verdict"] == (
            "set_aside"
        )
        back = (await client.put(url, json={"verdict": None})).json()
        assert back["verdict"] is None and back["verdict_at"] is None
        assert (await client.put(url, json={"verdict": "maybe"})).status_code == 422

        write.service(ctx).runner = ReadOnlyRunner()  # type: ignore[assignment]
        nothing = await settled_turn(client, session_id, "Only read it")
        assert nothing["changed_files"] == []
        refused = await client.put(
            f"{PREFIX}/turns/{nothing['turn_id']}/verdict", json={"verdict": "kept"}
        )
        assert refused.status_code == 409

        blocking = BlockingRunner()
        write.service(ctx).runner = blocking  # type: ignore[assignment]
        live = await client.post(f"{PREFIX}/turns", json={
            "session_id": session_id, "task": "A slow pass",
        })
        await asyncio.wait_for(blocking.started.wait(), 3)
        early = await client.put(
            f"{PREFIX}/turns/{live.json()['turn_id']}/verdict", json={"verdict": "kept"}
        )
        assert early.status_code == 409
        await client.post(f"{PREFIX}/turns/{live.json()['turn_id']}/cancel")
        missing = await client.put(f"{PREFIX}/turns/wt_none/verdict", json={"verdict": "kept"})
        assert missing.status_code == 404


@pytest.mark.asyncio
async def test_session_summary_says_where_each_session_stands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with write_client(tmp_path, monkeypatch) as (client, write, ctx, manuscript):
        busy = await new_session(client, manuscript)
        edit = await settled_turn(client, busy, "Improve the evaluation")
        fresh = await new_session(client, manuscript)

        rows = (await client.get(f"{PREFIX}/sessions/summary")).json()
        assert [r["session_id"] for r in rows] == [fresh, busy]
        assert rows[0]["latest"] is None and rows[0]["active"] is None
        assert (rows[0]["turns"], rows[0]["edits"], rows[0]["waiting"]) == (0, 0, 0)
        first = rows[1]
        assert (first["turns"], first["edits"], first["waiting"]) == (1, 1, 1)
        assert first["latest"]["turn_id"] == edit["turn_id"] and first["latest"]["changed"] == 1
        assert first["active"] is None and "diff_text" not in first["latest"]

        await client.put(f"{PREFIX}/turns/{edit['turn_id']}/verdict", json={"verdict": "kept"})
        blocking = BlockingRunner()
        write.service(ctx).runner = blocking  # type: ignore[assignment]
        live = (await client.post(f"{PREFIX}/turns", json={
            "session_id": busy, "task": "A slow pass",
        })).json()
        await asyncio.wait_for(blocking.started.wait(), 3)
        first = (await client.get(f"{PREFIX}/sessions/summary")).json()[1]
        assert (first["turns"], first["edits"], first["waiting"]) == (2, 1, 0)
        assert first["active"]["turn_id"] == live["turn_id"] == first["latest"]["turn_id"]
        assert first["latest"]["verdict"] is None
        assert (await client.get(f"{PREFIX}/sessions/summary?limit=1")).json()[0][
            "session_id"
        ] == fresh
        await client.post(f"{PREFIX}/turns/{live['turn_id']}/cancel")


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
                resumable = await client.get(f"{PREFIX}/sessions/{session_id}")
                assert resumable.json()["agent_session_id"] == "agent-slow"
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
