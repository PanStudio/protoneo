"""§12.3: the event WebSocket replays after ``seq`` and reconnects without loss or repeats."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import parse

BASE = "http://127.0.0.1:5002"


@pytest.fixture
async def gated(isolated_env: Path, kit: Any) -> AsyncIterator[tuple[FastAPI, KernelContext, Any]]:
    llm = kit.Gated(ScriptedLLM(default=kit.respond), lambda r: r.tags["kind"] == "synthesize")
    ctx = await build_context(isolated_env, llm, parse_fn=parse)
    app = create_app(ctx, [], legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            yield app, ctx, llm
    finally:
        await ctx.close()


async def test_reconnect_after_seq_receives_exactly_the_missed_events(
    gated: tuple[FastAPI, KernelContext, Any], kit: Any
) -> None:
    app, ctx, llm = gated
    token = app.state.token
    headers = {"Authorization": f"Bearer {token}"}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=BASE, headers=headers) as api:
        made = await api.post("/api/v1/runs", json=kit.generic_spec(max_concurrency=1))
        run_id = made.json()["run_id"]
        path = f"/api/v1/runs/{run_id}/events"
        first: list[dict[str, Any]] = []
        async with kit.WS(app, path, "after=0", token) as ws:
            await api.post(f"/api/v1/runs/{run_id}/start")
            while len([m for m in first if m["event_type"] == "turn_accepted"]) < 2:
                first.append(await ws.next_event())
        # Disconnected mid-run: the rest of the panel and the synthesis happen unseen.
        last = first[-1]["seq"]
        assert [m["seq"] for m in first] == list(range(1, last + 1))
        await kit.until(lambda: llm.waiting == 1)
        llm.gate.set()

        async def completed() -> bool:
            return (await api.get(f"/api/v1/runs/{run_id}")).json()["status"] == "completed"

        await kit.until(completed)
        stored = [r.seq for r in await ctx.store.events.read_after(run_id, last)]
        second: list[dict[str, Any]] = []
        async with kit.WS(app, path, f"after={last}", token) as ws:
            while not second or second[-1]["event_type"] != "run_completed":
                second.append(await ws.next_event())
            assert [m["seq"] for m in second] == stored
            # The socket outlives the terminal event: later durable events still arrive.
            async with ctx.events.tx() as etx:
                await etx.emit(run_id, "report_completed", {"template_id": "t"})
            late = await ws.next_event()
            assert (late["seq"], late["event_type"]) == (stored[-1] + 1, "report_completed")
        assert set(second[0]) == {"type", "seq", "event_type", "data", "created_at"}


async def test_unknown_run_closes_with_4404(
    gated: tuple[FastAPI, KernelContext, Any], kit: Any
) -> None:
    app, _, _ = gated
    async with kit.WS(app, "/api/v1/runs/run_nope/events", "", app.state.token) as ws:
        with pytest.raises(kit.WSClosed) as closed:
            await ws.receive()
    assert closed.value.code == 4404
