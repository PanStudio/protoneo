"""Integrity checks at intake: AI-use statements, the AI-writing score, number consistency."""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.review.intake.compliance import CHECKS_VERSION, ComplianceResult, check_compliance
from apps.review.intake.submissions import SubmissionStore, create_submission, ensure_compliance
from apps.review.manifest import ReviewApp
from apps.review.policy.policy import compliance_rules
from protoneo.core.spec import Locator, Span
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import parse

FILLER = (
    "We measure the latency of the allocator on each node and report the median of ten runs. "
    "The second experiment varies the page size while holding the working set fixed, and the "
    "third repeats both on a loaded system so that contention shows in the tail. "
)


def _span(seq: int, text: str, path: list[str], kind: str = "paragraph") -> Span:
    return Span(source_id="src_x", span_id=f"src_x:{seq:05d}", seq=seq, kind=kind,
                locator=Locator(page=1 + seq // 10, section_path=path), text=text)  # fmt: skip


def _paper(*extra: tuple[str, list[str]], abstract: str = "We study allocators.") -> list[Span]:
    spans = [
        _span(0, "# A Study of Allocators", ["A Study of Allocators"], "heading"),
        _span(1, "# Abstract", ["Abstract"], "heading"),
        _span(2, abstract, ["Abstract"]),
        _span(3, "# I. Introduction", ["I. Introduction"], "heading"),
    ]
    spans += [_span(4 + i, FILLER * 3, ["I. Introduction"]) for i in range(8)]
    spans += [_span(20 + i, text, path) for i, (text, path) in enumerate(extra)]
    return spans


def _check(spans: list[Span], name: str):
    return check_compliance("p", None, [("src_x", spans)]).check(name)


def test_a_count_stated_with_two_values_is_a_lead_citing_both_spans() -> None:
    spans = _paper(
        ("We evaluate on 375k production jobs from Fugaku.", ["I. Introduction"]),
        ("The test set holds 395k production jobs.", ["IV. Evaluation"]),
        ("Rounded, about 24,000 prediction tests ran; exactly 23,974 prediction tests.",
         ["IV. Evaluation"]),
        ("BrokerA reached 2 , 398 msg / sec and later 2 , 405 msg / sec.", ["V. Results"]),
    )  # fmt: skip
    check = _check(spans, "consistency")
    assert check.status == "warn"
    assert [f.note for f in check.findings] == ["'production job' stated as 375k and 395k"] * 2
    assert {f.span_id for f in check.findings} == {spans[-4].span_id, spans[-3].span_id}


def test_an_abstract_number_absent_from_the_paper_is_a_lead() -> None:
    spans = _paper(
        ("Allocation is 3 . 4 × faster on the GPU node.", ["V. Results"]),
        abstract="Allocation is 3 . 4 × faster, and pressure costs 40 % of throughput.",
    )
    check = _check(spans, "consistency")
    assert [f.note for f in check.findings] == [
        "abstract states 40%, which appears nowhere else in the paper"
    ]
    assert check.findings[0].quote and check.findings[0].span_id == spans[2].span_id


def test_the_panel_sees_consistency_leads_and_never_an_ai_writing_estimate() -> None:
    ack = "Claude assisted with drafting and editing; the authors reviewed all text."
    spans = _paper(
        ("We evaluate on 375k production jobs.", ["I. Introduction"]),
        ("The test set holds 395k production jobs.", ["IV. Evaluation"]),
        (ack, ["Acknowledgments"]),
    )
    result = check_compliance("p", None, [("src_x", spans)])
    assert "ai_writing" not in {c.check for c in result.checks}
    rules = compliance_rules(result.model_dump())
    assert "'production job' stated as 375k and 395k (span src_x:00020)" in rules
    assert "raise a weakness that cites both" in rules
    # A result stored when compliance still estimated AI writing reads, and stays hidden.
    stored = result.model_dump()
    legacy_ai = {"check": "ai_writing", "status": "warn", "detail": "AI 90/100", "score": 90}
    stored["checks"].append({**legacy_ai, "confidence": "high", "ai": {"disclosed": True}})
    legacy = ComplianceResult.model_validate(stored)
    assert "ai_writing" not in compliance_rules(legacy.model_dump())


@pytest.mark.asyncio
async def test_a_result_stored_before_the_current_checks_is_rerun(lineup_home: Path) -> None:
    ctx = await build_context(
        lineup_home, ScriptedLLM(), manifests=[ReviewApp().manifest()], lineup="synthetic",
        parse_fn=parse,
    )  # fmt: skip
    try:
        row = await ctx.sources.ingest_text("# Paper\n\n## Abstract\n\nText.\n", title="paper")
        submission = await create_submission(ctx, "adaptive_venue", [row.source_id])
        fresh = await ensure_compliance(ctx, submission)
        assert fresh.version == CHECKS_VERSION
        old = fresh.model_copy(update={"version": 1, "checks": fresh.checks[:1]})
        await SubmissionStore(ctx).set_compliance(submission.submission_id, old)
        rerun = await ensure_compliance(ctx, submission)
    finally:
        await ctx.close()
    assert rerun.version == CHECKS_VERSION
    assert "consistency" in {c.check for c in rerun.checks}
