"""The agenda gate (D-36): an agenda from the ledger alone, and picks that scope the debate."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.review.agenda import build_agenda
from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
PREFIX = "/api/v1/apps/review"


@pytest.mark.asyncio
async def test_agenda_comes_from_the_ledger_and_picks_scope_the_debate(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:  # fmt: skip
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    llm = ScriptedLLM(default=review_responder)
    ctx = await build_context(
        lineup_home, llm, manifests=[ReviewApp().manifest()], lineup="synthetic", parse_fn=parse,
    )  # fmt: skip
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
            job = await launch(ctx, LaunchRequest(
                source_ids=[source.source_id], program_id="adaptive_venue", role="author",
                chair=True, gates=["assessments"],
            ))  # fmt: skip
            await ctx.runs.executor.wait(job.run_id)
            before_calls = len(llm.calls)
            state = await ctx.runs.state(job.run_id)
            panel = [p.participant_id for p in state.spec.participants
                     if "respond" in p.capabilities]  # fmt: skip
            built = build_agenda(state.ledger, state.spec.criteria, panel)
            assert built and built == build_agenda(state.ledger, state.spec.criteria, panel)
            assert len(llm.calls) == before_calls
            reject = next(i for i in built if i.kind == "reject_case")
            assert reject.quote and reject.span_id and reject.ask

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                view = (await client.get(f"{PREFIX}/jobs/{job.job_id}/agenda")).json()
                assert view["gate_open"] and view["items"]
                sent = await client.post(
                    f"{PREFIX}/jobs/{job.job_id}/agenda/continue",
                    json={"selected": [reject.item_id]},
                )
                assert sent.status_code == 202, sent.text
            await ctx.runs.executor.wait(job.run_id)
            turns = await ctx.store.turns.list_for_run(job.run_id)
    finally:
        await ctx.close()
    debated = {t.participant_id for t in turns if t.phase == "debate"}
    assert debated == set(reject.ask)
