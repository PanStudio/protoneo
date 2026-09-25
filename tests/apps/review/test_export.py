"""Author report exports: the distribution table, quoted span text, provenance and a PDF."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from apps.review.export import export_markdown, export_pdf
from apps.review.jobs import VENUE_POLICY, LaunchRequest, launch
from apps.review.manifest import ReviewApp
from apps.review.orchestrate import finish_run
from apps.review.programs import PolicyAck
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"


@pytest.mark.asyncio
async def test_markdown_and_pdf_exports(
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    ctx = await build_context(
        lineup_home, ScriptedLLM(default=review_responder),
        manifests=[ReviewApp().manifest()], lineup="synthetic", parse_fn=parse,
    )  # fmt: skip
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        ack = PolicyAck(
            acknowledged_at="2026-09-25T10:00:00Z", text_version=VENUE_POLICY.text_version
        )
        job = await launch(ctx, LaunchRequest(
            source_ids=[source.source_id], program_id="adaptive_venue", role="reviewer",
            seed=2, policy_ack=ack,
        ))  # fmt: skip
        await ctx.runs.run_until_done(job.run_id)
        await finish_run(ctx, job.run_id)
        report = await ctx.reports.latest(job.run_id, "author_report")
        spans = {s.span_id: s for s in await ctx.sources.spans(source.source_id)}
        name, mime, data = await export_markdown(ctx, job.run_id)
        pdf_name, pdf_mime, pdf = await export_pdf(ctx, job.run_id, report_id=report.report_id)
    finally:
        await ctx.close()

    assert report is not None and report.status == "completed"
    assert "Venue-policy warning p04-2026-09-24 acknowledged at 2026-09-25T10:00:00Z" in report.body
    assert "Program: Adaptive venue review (`adaptive_venue`, venue)" in report.body

    text = data.decode("utf-8")
    stem = f"author_report_{job.run_id}_r{report.revision}"
    assert (name, mime) == (f"{stem}.md", "text/markdown; charset=utf-8")
    assert "| Criterion | Decision | Method | Stances |" in text
    merit = next(line for line in text.splitlines() if line.startswith("| Overall merit |"))
    assert "Skeptic: 4" in merit and "Technical soundness reviewer: 2" in merit

    cited = {c.span_id for s in report.sections for c in s.citations if c.span_id}
    assert cited
    appendix = text.split("## Cited passages", 1)[1]
    for span_id in cited:
        assert f"**Span `{span_id}`**" in appendix
        first = spans[span_id].text.strip().splitlines()[0]
        assert f"> {first}" in appendix

    assert (pdf_name, pdf_mime) == (f"{stem}.pdf", "application/pdf")
    assert pdf.startswith(b"%PDF")
