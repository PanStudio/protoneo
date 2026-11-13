"""Integrity checks at intake: AI-use statements, the AI-writing score, number consistency."""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.review.intake.compliance import CHECKS_VERSION, check_compliance
from apps.review.intake.integrity import STYLE_CEILING
from apps.review.intake.submissions import SubmissionStore, create_submission, ensure_compliance
from apps.review.manifest import ReviewApp
from apps.review.policy.policy import compliance_rules
from protoneo.core.spec import Locator, Span
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import parse
from protoneo.sources.verify import verify_quote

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


def test_a_statement_that_ai_assisted_the_text_scores_high_and_cites_it() -> None:
    ack = "Claude assisted with drafting and editing; the authors reviewed all code and text."
    spans = _paper((ack, ["Acknowledgments"]))
    check = _check(spans, "ai_writing")
    assert check.status == "warn" and check.confidence == "high" and (check.score or 0) >= 90
    [finding] = check.findings
    assert finding.note == "AI-use statement covering text"
    assert check.ai and check.ai.disclosed and check.ai.vendors == ["Anthropic"]
    assert verify_quote(finding.quote, spans[-1]) == "verified"


def test_a_code_only_statement_is_reported_but_leaves_the_score_to_style() -> None:
    ack = "Generative AI (GitHub Copilot) assisted debugging; the authors reviewed all text."
    check = _check(_paper((ack, ["Acknowledgment"])), "ai_writing")
    assert check.status == "pass" and check.confidence == "low" and (check.score or 0) < 55
    assert [f.note for f in check.findings] == ["AI-use statement covering code"]
    assert check.ai and check.ai.scopes == ["code"] and check.ai.vendors == ["GitHub"]


def test_a_paper_about_llms_is_not_an_ai_use_statement() -> None:
    body = "GPT-4 was used to predict the runtime, and Llama refined its estimate each round."
    check = _check(_paper((body, ["IV. Evaluation"])), "ai_writing")
    assert check.findings == [] and "no AI-use statement found" in check.detail


SLOP = (
    "Notably, this pivotal result underscores the intricate landscape; it is worth noting "
    "that it plays a crucial role, not as a detail but as a design choice. Overall, the "
    "findings showcase a seamless path: taken together, they delve into the realm of "
    "memory, making the cost explicit. Importantly, this matters rather than distracts. "
)


def test_patterns_recurring_in_every_section_score_higher_than_in_one() -> None:
    sections = [f"{n}. Results" for n in ("II", "III", "IV", "V", "VI", "VII")]
    spread = _check(_paper(*[(SLOP * 3, [p]) for p in sections]), "ai_writing")
    one = _check(_paper(*[(SLOP * 3, ["II. Results"]) for _ in sections]), "ai_writing")
    assert spread.ai and one.ai and spread.ai.recurring_in > one.ai.recurring_in
    assert (one.score or 0) < (spread.score or 0) <= STYLE_CEILING
    assert spread.status == "warn" and spread.confidence != "high"
    assert spread.findings and spread.findings[0].note.startswith("style markers:")
    vocabulary = next(s for s in spread.ai.signals if s.name == "vocabulary")
    assert vocabulary.strength == 1 and vocabulary.examples
    plain = _check(_paper(), "ai_writing")
    assert plain.status == "pass" and (plain.score or 0) < (one.score or 0)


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


def test_the_panel_sees_integrity_leads_and_is_told_not_to_score_the_prose() -> None:
    spans = _paper(
        ("We evaluate on 375k production jobs.", ["I. Introduction"]),
        ("The test set holds 395k production jobs.", ["IV. Evaluation"]),
    )
    rules = compliance_rules(check_compliance("p", None, [("src_x", spans)]).model_dump())
    assert "'production job' stated as 375k and 395k (span src_x:00020)" in rules
    assert "raise a weakness that cites both" in rules
    assert "do not lower a criterion for prose that reads as machine-written" in rules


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
    assert {"ai_writing", "consistency"} <= {c.check for c in rerun.checks}
