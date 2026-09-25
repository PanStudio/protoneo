"""Stage 1 exit gate: a run started over HTTP survives a server kill and resumes (I-6, I-7)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from protoneo.api.factory import create_app
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import parse

BASE = "http://127.0.0.1:5002"
PANEL = ("p_a", "p_b", "p_c", "p_syn")


async def _server(home: Path, llm: LLMGateway) -> tuple[KernelContext, Any]:
    ctx = await build_context(home, llm, parse_fn=parse)
    app = create_app(ctx, [], legacy=False, cors_origins=[])
    return ctx, app


def _client(app: Any) -> httpx.AsyncClient:
    headers = {"Authorization": f"Bearer {app.state.token}"}
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE, headers=headers)


async def test_run_resumes_through_the_api_after_a_server_kill(
    isolated_env: Path, kit: Any
) -> None:
    first = ScriptedLLM(default=kit.respond)
    gated = kit.Gated(first, lambda r: r.tags["participant_id"] == "p_c")
    ctx, app = await _server(isolated_env, gated)
    async with app.router.lifespan_context(app), _client(app) as api:
        text = (kit.FIXTURES / "synthetic_proposal.md").read_text()
        sid = (await api.post("/api/v1/sources", json={"text": text, "title": "P"})).json()
        await kit.until(lambda: _status(api, f"/api/v1/sources/{sid['source_id']}", "ready"))
        spec = kit.generic_spec(sid["source_id"], max_concurrency=1)
        run_id = (await api.post("/api/v1/runs", json=spec)).json()["run_id"]
        await api.post(f"/api/v1/runs/{run_id}/start")
        await kit.until(lambda: gated.waiting == 1)  # p_a and p_b accepted, p_c in flight
    await ctx.close()  # the kill: the run task is cancelled and the run stays resumable

    second = ScriptedLLM(default=kit.respond)
    ctx2, app2 = await _server(isolated_env, second)
    try:
        async with app2.router.lifespan_context(app2), _client(app2) as api:
            await kit.until(lambda: _status(api, f"/api/v1/runs/{run_id}", "completed"))
            run = (await api.get(f"/api/v1/runs/{run_id}")).json()
            turns = (await api.get(f"/api/v1/runs/{run_id}/turns")).json()["items"]
            ledger = (await api.get(f"/api/v1/runs/{run_id}/ledger")).json()["items"]
    finally:
        await ctx2.close()
    assert [first.count(participant_id=p) for p in PANEL] == [1, 1, 0, 0]
    assert [second.count(participant_id=p) for p in PANEL] == [0, 0, 1, 1]
    assert {(t["status"], t["attempts"]) for t in turns} == {("accepted", 1)} and len(turns) == 4
    assert [e["kind"] for e in ledger] == ["stance"] * 3 + ["note", "decision"]
    assert run["summary"]["decisions"][0]["value"] == 3


async def _status(api: httpx.AsyncClient, path: str, wanted: str) -> bool:
    return bool((await api.get(path)).json()["status"] == wanted)
