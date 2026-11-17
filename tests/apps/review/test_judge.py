"""The lineup's judge phase: an audit of the finished reviewer report, recorded on the run."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from apps.review.api.jobs import _report_state
from apps.review.judge import JUDGE_PHASE, JUDGED, Judgment, judgments
from apps.review.judge_prompt import SCORES
from apps.review.orchestrate import finish_run, program_for_run, review_file
from apps.review.policy import ReviewPolicy
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import open_kernel
from protoneo.sources.parsers import parse
from tests.apps.review.conftest import LINEUP_YAML

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
JUDGED_LINEUP = LINEUP_YAML.replace(
    "  report_writer: big\n", "  report_writer: big\n  judge: mid\n"
)
JUDGED_LINEUP = JUDGED_LINEUP.replace("synthesize, report]", "synthesize, report, judge]")
_SPAN = re.compile(r"^⟦(s\d*:\d+)⟧ (.+)$", re.M)


def _judge_output(req: LLMRequest) -> dict[str, Any]:
    span, text = _SPAN.findall(req.messages[-1].content)[3]
    quote = " ".join(text.split()[:8])

    def finding(excerpt: str, type_: str, span: str = "", quote: str = "") -> dict[str, str]:
        return {"section": "Summary", "review_excerpt": excerpt, "type": type_,
                "severity": "major", "span": span, "source_quote": quote,
                "explanation": "Checked against the paper."}  # fmt: skip

    return {
        "scores": dict.fromkeys(SCORES, 3),
        "verdict": {"value": 2, "agree": False, "note": "The evaluation is thinner."},
        "findings": [
            finding("The panel was split on overall merit.", "panel_leak", span, quote),
            finding("The system was evaluated on 512 GPUs.", "unsupported"),
            finding("", "missed_issue", span, "words that are not in this span at all"),
            finding("", "missed_issue", "s:9999", quote),
            finding("", "missed_issue"),
        ],
    }


@pytest.mark.asyncio
async def test_the_judge_audits_the_reviewer_report_and_checks_its_findings(
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any] | str],
) -> None:
    (lineup_home / "lineups" / "synthetic.yaml").write_text(JUDGED_LINEUP, encoding="utf-8")
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))

    def respond(req: LLMRequest) -> dict[str, Any] | str:
        return _judge_output(req) if req.tags.get("phase") == JUDGE_PHASE else review_responder(req)

    llm = ScriptedLLM(default=respond)
    ctx = await open_kernel(
        policies={"review": ReviewPolicy()}, lineup="synthetic", home=lineup_home,
        db_path=lineup_home / "data" / "protoneo.db", llm=llm, parse_fn=parse,
    )  # fmt: skip
    try:
        first = await review_file(ctx, FIXTURE, program_id="adaptive_venue", seed=3)
        assert llm.count(phase=JUDGE_PHASE) == 0  # only the reviewer report is judged
        result = await finish_run(ctx, first.run_id, ["reviewer_report"])
        record = await ctx.runs.record(first.run_id)
        judged = (await judgments(ctx, first.run_id))["reviewer_report"]
        audited = await ctx.reports.get(judged.report_id)
        turns = [t for t in (await ctx.runs.record(first.run_id)).turns if t.phase == JUDGE_PHASE]
        audit = Judgment.model_validate(min(turns, key=lambda t: t.created_at or "").output)
        events = [e for e in await ctx.store.events.read_after(first.run_id) if e.type == JUDGED]
        latest = await ctx.reports.latest(first.run_id, "reviewer_report")
        program = await program_for_run(ctx, record.spec)
        state = _report_state(
            ctx, program, record.spec, "reviewer_report", latest, role_report=False, building=False,
            judgment=judged,
        )  # fmt: skip
        stale = judged.model_copy(update={"report_id": "rep_older"})
        old = _report_state(
            ctx, program, record.spec, "reviewer_report", latest, role_report=False, building=False,
            judgment=stale,
        )  # fmt: skip
    finally:
        await ctx.close()

    assert result.reports["reviewer_report"][1] == "completed"
    # The grounded major leak sends its section back once, and the judge reads the repaired
    # revision once: two audits, never more.
    first_request, recheck_request = llm.calls_matching(phase=JUDGE_PHASE)
    request = first_request
    assert request.model == recheck_request.model == "edge/mid-model"
    prompt = request.messages[-1].content
    assert "=== REVIEW ===\nRatings:\n- " in prompt and "The panel was split" in prompt
    assert "⟦" not in prompt.split("=== REVIEW ===", 1)[1]

    assert len(turns) == 2
    for turn in turns:
        assert (turn.participant_id, turn.status, turn.model_requested) == (
            "p_judge", "accepted", "edge/mid-model",
        )  # fmt: skip
    assert audit.repaired_to == judged.revision > audit.revision
    assert audited.revision == judged.revision
    assert [d.status for d in audit.dispositions] == [
        "unresolved", "rejected", "rejected", "rejected", "rejected",
    ]  # fmt: skip
    assert audit.text_sha and audit.text_sha != "" and judged.dispositions
    assert judged.status == "completed" and judged.report_id == latest.report_id
    assert (judged.self_judged, judged.same_family) == (False, True)  # mid and big are fam_b
    assert judged.verdict is not None and judged.verdict.value == 2
    checks = [(f.excerpt_found, f.quote_status, f.grounded) for f in judged.findings]
    assert checks == [
        (True, "verified", True),
        (False, "none", False),
        (None, "unverified", False),
        (None, "missing_span", False),
        (None, "none", False),
    ]
    stored = json.loads((result.out_dir / "judge.json").read_text())
    assert stored["recheck"]["report_id"] == latest.report_id
    assert stored["audit"]["report_id"] == audit.report_id
    assert [e.data["grounded_findings"] for e in events] == [1, 1]
    assert "p_judge" not in result.metrics_path.read_text(encoding="utf-8")
    assert state.judge == judged and old.judge is None


def test_each_finding_gets_a_disposition_and_only_unprotected_major_ones_are_repaired() -> None:
    from apps.review.audit import dispose, repair_plan
    from apps.review.judge import JudgeFinding
    from protoneo.sdk import Report, ReportSection

    def section(sid: str, body: str) -> ReportSection:
        return ReportSection(section_id=sid, title=sid.title(), body_md=body, status="done")

    def found(excerpt: str, type_: str, severity: str = "major") -> JudgeFinding:
        return JudgeFinding(
            section="", review_excerpt=excerpt, type=type_, severity=severity, span="",
            source_quote="", explanation="", excerpt_found=True, quote_status="none",
            grounded=True,
        )  # fmt: skip

    before = Report(
        report_id="r1", run_id="run", template_id="reviewer_report", revision=1,
        status="completed", structured={}, protected_fields=["section:mine"],
        sections=[section("weak", "The baseline must add RDMA. Fig. 3 peaks at 41 ms."),
                  section("mine", "I insist on a multi-site study.")],
    )  # fmt: skip
    audit = Judgment(
        report_id="r1", template_id="reviewer_report", revision=1, status="completed",
        model="m", self_judged=False, same_family=False, created_at="t",
        findings=[found("The baseline must add RDMA.", "disproportionate"),
                  found("Fig. 3 peaks at 41 ms.", "cannot_verify", "minor"),
                  found("I insist on a multi-site study.", "disproportionate")],
    )  # fmt: skip
    plan = repair_plan(audit, before)
    assert plan == {"weak": [0]}  # the reviewer's own section is never rewritten
    after = before.model_copy(update={"revision": 2, "sections": [
        section("weak", "An RDMA baseline would be an optional extension. Fig. 3 peaks at 41 ms."),
        before.sections[1],
    ]})  # fmt: skip
    clean = audit.model_copy(update={"revision": 2, "findings": []})
    assert [(d.status, d.section_id) for d in dispose(audit, before, plan, after, clean)] == [
        ("corrected", "weak"), ("accepted", "weak"), ("unresolved", "mine"),
    ]
    again = clean.model_copy(
        update={"findings": [found("Fig. 3 peaks at 41 ms.", "cannot_verify")]}
    )
    assert dispose(audit, before, plan, before, again)[0].status == "unresolved"
