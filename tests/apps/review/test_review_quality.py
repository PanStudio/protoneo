"""Review content quality: reports carry the reasons behind a rating; the judge reads them right."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

from apps.review.judge import _prompt, form_text, review_text
from apps.review.policy import ReviewPolicy
from apps.review.programs import FormField, ReviewForm, load_program
from apps.review.reports.reviewer_report import (
    CARRIER_NOTE,
    MAX_WORDS,
    STRENGTHS_ONLY_NOTE,
    _sections,
)
from protoneo.core.scale import Scale
from protoneo.core.spec import Citation, Span
from protoneo.core.turns import TurnKind
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.probes.report_bindings import render_selectors, select
from protoneo.probes.report_types import ReportSection, parse_selector
from protoneo.sdk import Criterion, Report
from tests.apps.review.conftest import SPEC, request_for


def _text(field_id: str, question: str, required: bool, instructions: str = "") -> FormField:
    return FormField(field_id=field_id, question=question, instructions=instructions,
                     kind="text", required=required, source="section", ref=field_id)  # fmt: skip


def _sections_for(*fields: FormField) -> dict[str, object]:
    program = load_program("adaptive_venue").model_copy(
        update={"review_form": ReviewForm(format="linklings", fields=list(fields))}
    )
    return {s.section_id: s for s in _sections(program)}


def test_a_form_without_a_weaknesses_question_puts_them_in_the_next_text_question() -> None:
    sections = _sections_for(
        _text("strengths", "Strengths (required)", True, "List the positive aspects."),
        _text("committee", "Comments for the Committee", False, "Only the committee sees these."),
    )
    committee = sections["committee"]
    assert "claims:tag=weakness" in committee.include and committee.max_words == MAX_WORDS
    assert committee.instructions.endswith(CARRIER_NOTE) and not committee.required


def test_an_optional_weaknesses_question_gets_every_claim_but_a_required_one_is_kept() -> None:
    sections = _sections_for(
        _text("summary", "Summary", True),
        _text("strengths", "Strengths", True),
        _text("weak", "Weaknesses", False),
        _text("committee", "Comments for the Committee", False),
    )
    assert "claims:tag=weakness" in sections["weak"].include
    assert "claims:tag=weakness" not in sections["committee"].include
    kept = _sections_for(_text("strengths", "Strengths", True), _text("weak", "Weaknesses", True),
                         _text("committee", "Comments for the Committee", False))  # fmt: skip
    assert CARRIER_NOTE not in kept["weak"].instructions
    assert "claims:tag=weakness" not in kept["committee"].include


def test_a_strengths_only_form_asks_each_strength_to_state_its_limits() -> None:
    sections = _sections_for(_text("strengths", "Strengths", True, "List the positive aspects."))
    assert sections["strengths"].instructions.endswith(STRENGTHS_ONLY_NOTE)
    both = _sections_for(_text("sw", "Strengths and weaknesses", True))
    assert STRENGTHS_ONLY_NOTE not in both["sw"].instructions


def _report(decisions: dict[str, dict[str, object]], body: str = "") -> Report:
    return Report(
        report_id="rep_1", run_id="run_1", template_id="reviewer_report", revision=1,
        status="completed", structured={"decisions": decisions},
        sections=[ReportSection(section_id="strengths", title="Strengths", body_md=body,
                                status="done")],
    )  # fmt: skip


def test_the_judge_reads_an_unlabeled_rating_on_its_scale_not_as_yes() -> None:
    soundness = Criterion(criterion_id="soundness", title="Technical soundness",
                          scale=Scale(kind="numeric", min=1, max=5, step=1))  # fmt: skip
    decided = {"status": "decided", "event_id": "e1"}
    report = _report({
        "soundness": {**decided, "criterion_id": "soundness", "title": "Technical soundness",
                      "value": 4, "label": None},
        "artifact": {**decided, "criterion_id": "artifact", "title": "Artifact", "value": False},
    })  # fmt: skip
    text = review_text(report, [soundness])
    assert "- Technical soundness: 4 on a scale of 1 to 5" in text
    assert "- Artifact: no" in text and ": yes" not in text


def test_the_judge_audits_each_answer_against_the_venue_form() -> None:
    merit = FormField(
        field_id="overall_merit",
        question="Overall Merit",
        kind="choice",
        required=True,
        source="criterion",
        ref="overall_merit",
        options=["1. REJECT", "2. BORDERLINE", "3. ACCEPT"],
        values=[1, 2, 3],
    )
    expertise = FormField(
        field_id="expertise",
        question="Reviewer Expertise",
        kind="choice",
        required=True,
        source="human",
        options=["1. Some", "2. Expert"],
    )
    form = ReviewForm(format="linklings", fields=[
        _text("strengths", "Strengths", True, "List the positive aspects of the paper."),
        _text("committee", "Comments for the Committee", False, "Only the committee sees these."),
        merit, expertise,
    ])  # fmt: skip
    record = cast(Any, SimpleNamespace(spec=SimpleNamespace(criteria=[])))
    [_, task] = _prompt(record, _report({}, "Clear design."), [], "VenueX", form)
    assert "- Strengths (required, a written answer): List the positive aspects" in task.content
    assert "Comments for the Committee (optional, a written answer; for the committee only)" in (
        task.content
    )
    assert "Reviewer Expertise (required, answered by the reviewer in person; not part" in (
        task.content
    )
    assert "a question the form does not ask is not missing" in task.content
    [_, plain] = _prompt(record, _report({}, "Clear design."), [], "VenueX")
    assert "review form" not in plain.content


def test_an_unbacked_unverified_claim_never_reaches_the_writer() -> None:
    """Rule 6: a claim whose quote or numbers failed the check stays out of the writer's
    record and the report's lists, unless another seat backs it with a verified citation;
    then the writer still sees what failed."""
    claim = LedgerEvent(
        run_id="r", seq=1, event_id="e1", local_id="l1", kind="claim", speaker="p_technical",
        text="PPO reaches only a 2.3x speedup at scale.", tags=["weakness"],
        created_at=datetime(2026, 1, 1, tzinfo=UTC), verification="partially_verified",
        citations=[Citation(span_id="s:1", quote="PPO scales out", status="verified")],
        ext={"unsupported_numbers": ["2.3x"]},
    )  # fmt: skip
    wrong = claim.model_copy(update={
        "seq": 2, "event_id": "e2", "local_id": "l2", "verification": "unverified",
        "text": "The paper reports no baseline.", "ext": {},
        "citations": [Citation(span_id="s:2", quote="no such words", status="unverified")],
    })  # fmt: skip
    own = claim.model_copy(update={
        "seq": 3, "event_id": "e3", "local_id": "l3", "kind": "support", "targets": ["e1"],
        "verification": "verified", "tags": [], "ext": {},
    })  # fmt: skip
    alone = reduce([claim, wrong, own])
    assert render_selectors(["claims:tag=weakness"], alone, SPEC) == "[claims:tag=weakness]\n(none)"
    assert select(parse_selector("claims"), alone, SPEC) == []

    backing = own.model_copy(update={"speaker": "p_skeptic"})
    backed = reduce([claim, wrong, backing])
    text = render_selectors(["claims:tag=weakness"], backed, SPEC)
    assert "(partially_verified; numbers not found in its quotes: 2.3x)" in text
    assert "e2" not in text
    assert [i["event_id"] for i in select(parse_selector("claims"), backed, SPEC)] == ["e1"]


def test_both_writers_keep_number_scope_and_never_settle_a_dispute() -> None:
    from apps.review.reports import author_report as author
    from apps.review.reports import reviewer_report as reviewer

    for persona in (author.WRITER_PERSONA, reviewer.WRITER_PERSONA):
        assert persona.endswith(author.EVIDENCE_RULES + author.PROSE_RULES)
        assert "not found in its quotes" in persona
        assert '"but", "however" or "except"' in persona
        assert "Never name the record, the ledger or its checks" in persona
        assert "never say the authors answered or ignored one" in persona
        assert "A ratio or speedup has two sides" in persona
        assert "the source sentence decides" in persona
    seat = ReviewPolicy().system_rules(SPEC.participants[0], SPEC)
    assert "A ratio or speedup has two sides" in seat
    assert "is not the system's gain over that competitor" in seat
    assert "never settle an open dispute" in reviewer.WRITER_PERSONA
    assert "Panelist B" in author.WRITER_PERSONA


def test_on_a_strengths_only_form_the_judge_expects_limits_inside_the_strengths() -> None:
    strengths = _text("strengths", "Strengths", True, "List the positive aspects of the paper.")
    committee = _text("committee", "Comments for the Committee", False, "Only the committee.")
    alone = ReviewForm(format="linklings", fields=[strengths])
    assert "only inside its strengths" in form_text(alone)
    assert "a result the review never praises is not missing" in form_text(alone)
    assert "only inside its strengths" not in form_text(
        ReviewForm(format="linklings", fields=[strengths, committee])
    )


def test_every_seat_sees_the_same_roster_of_assessing_seats_and_their_remits() -> None:
    policy = ReviewPolicy()
    rules = {policy.system_rules(p, SPEC) for p in SPEC.participants}
    assert len(rules) == 1
    roster = rules.pop().split("# This panel", 1)[1]
    seats = [p for p in SPEC.participants if "assess" in p.capabilities]
    assert len(seats) > 1 and all(f"- {p.role}\n" in roster for p in seats)
    assert "- Synthesizer" not in roster and "own remit" in roster
    alone = SPEC.model_copy(update={"participants": seats[:1]})
    assert "# This panel" not in policy.system_rules(seats[0], alone)


def test_each_seat_is_told_its_points_come_from_its_own_remit() -> None:
    policy = ReviewPolicy()
    seats = [p for p in SPEC.participants if "assess" in p.capabilities]
    tasks = {
        p.role: policy.contract(
            request_for(TurnKind.ASSESS, p.participant_id, "open"), p, SPEC
        ).instructions
        for p in seats
    }
    assert len(seats) > 1 and len(set(tasks.values())) == len(seats)
    for role, task in tasks.items():
        head = task.split("\n- summary:", 1)[0]
        assert f"You are the panel's {role}." in head and "remit under YOUR ROLE" in head
    assert len({t.replace(f"panel's {r}.", "") for r, t in tasks.items()}) == 1


def test_the_judge_never_sees_a_figure_description_and_seats_trust_the_text_over_one() -> None:
    from apps.review.judge import _findings, _paper
    from protoneo.sources.segment import FIGURE_DESCRIBED

    texts = [
        ("paragraph", "Kestrel beats TCMalloc by 2x."),
        ("figure", f"{FIGURE_DESCRIBED} The bars show TCMalloc above Kestrel at every size."),
        ("caption", "Figure 4: RAM operations throughput."),
    ]
    spans = [
        Span(source_id="s", span_id=f"s:{i}", seq=i, kind=kind, text=text)
        for i, (kind, text) in enumerate(texts, 1)
    ]
    record = cast(Any, SimpleNamespace(spec=SimpleNamespace(criteria=[])))
    [_, task] = _prompt(record, _report({}, "Kestrel beats TCMalloc by 2x."), spans, "HPDC")
    rules, paper = task.content.split("=== PAPER ===", 1)
    assert "TCMalloc above Kestrel" not in paper and "description is withheld" in paper
    assert "Figure 4: RAM operations throughput." in paper
    assert "is cannot_verify and minor, never factual_error or" in rules
    [finding] = _findings(
        [{"type": "missed_issue", "severity": "major", "explanation": "TCMalloc leads.",
          "span": "s:2", "source_quote": "The bars show TCMalloc above Kestrel"}],
        "Kestrel beats TCMalloc by 2x.", _paper(spans),
    )  # fmt: skip
    assert finding.quote_status != "verified" and not finding.grounded
    seat = ReviewPolicy().system_rules(SPEC.participants[0], SPEC)
    assert "the description is the likelier error" in seat
    assert "never fault the paper for them" in seat
