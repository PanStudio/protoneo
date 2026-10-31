"""A finished review over the kernel API: interview a panelist, export the author report."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from apps.review.orchestrate import finish_run
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
TOKEN = "t" * 43


@pytest.mark.asyncio
async def test_interview_and_exports_through_the_api(
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    manifest = ReviewApp().manifest()
    ctx = await build_context(
        lineup_home, ScriptedLLM(default=review_responder), manifests=[manifest],
        lineup="synthetic", parse_fn=parse,
    )  # fmt: skip
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        job = await launch(
            ctx, LaunchRequest(source_ids=[source.source_id], program_id="adaptive_venue", seed=3)
        )
        await ctx.runs.run_until_done(job.run_id)
        await finish_run(ctx, job.run_id)
        before = (await ctx.runs.record(job.run_id)).decisions
        app = create_app(ctx, [manifest], token=TOKEN, legacy=False)
        transport = httpx.ASGITransport(app=app)
        headers = {"Authorization": f"Bearer {TOKEN}"}
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1", headers=headers
        ) as api:
            run = f"/api/v1/runs/{job.run_id}"
            asked = await api.post(
                f"{run}/interviews",
                json={"participant_id": "p_skeptic", "question": "Why is the evaluation thin?"},
            )
            md = await api.get(f"{run}/export", params={"format": "markdown"})
            pdf = await api.get(f"{run}/export", params={"format": "pdf"})
            templates = await api.post(f"{run}/reports", json={"template_id": "nope"})
        after = (await ctx.runs.record(job.run_id)).decisions
    finally:
        await ctx.close()

    assert asked.status_code == 200, asked.text
    answer = asked.json()
    assert answer["status"] == "accepted" and answer["verification"] == "verified"
    assert after == before
    assert md.status_code == 200 and b"| Criterion | Decision |" in md.content
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert templates.status_code == 404 and "author_report" in templates.text
