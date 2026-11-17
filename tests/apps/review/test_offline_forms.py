"""Offline form export: ratings come from the ledger, missing required answers are named."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from apps.review.export.offline_forms import MissingFields, form_answers
from apps.review.linklings import Fill, block_for, fill, parse, parse_linklings
from apps.review.programs import FormField, ReviewForm

FORM = Path(__file__).parents[2] / "fixtures" / "forms" / "linklings_synthetic.txt"

REVIEW_FORM = ReviewForm(
    format="linklings",
    fields=[
        FormField(field_id="strengths", question="Strengths", kind="text", required=True,
                  source="section", ref="strengths"),
        FormField(field_id="committee", question="Comments for the Committee", kind="text",
                  required=False, source="section", ref="committee"),
        FormField(field_id="overall_merit", question="Overall Merit", kind="choice",
                  required=True, source="criterion", ref="overall_merit",
                  options=["1. REJECT: The paper should not appear.",
                           "2. BORDERLINE: The paper could go either way.",
                           "3. ACCEPT: The paper should appear."],
                  values=[1, 2, 3]),
        FormField(field_id="expertise", question="Reviewer Expertise", kind="choice",
                  required=True, source="human",
                  options=["1. Some familiarity", "2. Expert"]),
    ],
)  # fmt: skip


def _read() -> str:
    with open(FORM, encoding="utf-8", newline="") as fh:
        return fh.read()


def test_missing_required_human_answer_is_named() -> None:
    with pytest.raises(MissingFields) as err:
        form_answers(REVIEW_FORM, "syn001", decisions={"overall_merit": 2},
                     sections={"strengths": "Clear."}, human={})  # fmt: skip
    assert err.value.fields == ["Reviewer Expertise (expertise)"]


def test_missing_decision_blocks_export() -> None:
    with pytest.raises(MissingFields, match="Overall Merit"):
        form_answers(REVIEW_FORM, "syn001", decisions={}, sections={"strengths": "Clear."},
                     human={"expertise": "2"})  # fmt: skip


def test_fill_takes_rating_from_ledger_and_keeps_other_blocks() -> None:
    text = _read()
    answers = form_answers(
        REVIEW_FORM, "syn002", decisions={"overall_merit": 3.0},
        sections={"strengths": "Clear motivation."}, human={"expertise": "Expert"},
    )  # fmt: skip
    assert [(a.field_id, a.origin) for a in answers] == [
        ("strengths", "report"),
        ("overall_merit", "ledger"),
        ("expertise", "human"),
    ]
    out = fill(text, "syn002", [Fill(a.question, a.kind, a.value) for a in answers])
    assert out.count("\n") == out.count("\r\n")
    merit = block_for(parse(out), "syn002").question("Overall Merit")
    selected = [o for o in out.splitlines()[merit.end + 1 : merit.stop] if o.startswith("3.")]
    assert selected == ["3. ACCEPT: The paper should appear."]
    assert "Clear motivation." in out
    before, after = parse(text), parse(out)
    first = before[0]
    assert text.splitlines()[first.start : first.stop] == out.splitlines()[first.start : first.stop]
    assert fill(out, "syn002", [Fill("Overall Merit", "choice", "3")]) == out
    assert len(after) == 2


def test_a_guidance_line_under_a_text_question_introduces_the_next_question() -> None:
    template = parse_linklings(FORM.read_text())
    kinds = {q.title: (q.kind, q.options) for q in template.questions}
    assert kinds["Comments for the Committee"] == ("text", [])
    assert template.guidance == ["Overall Merit. Keep the rating consistent with the review."]
    assert kinds["Send me a copy by email?"] == ("confirm", ["yes"])


@pytest.mark.parametrize("eol", ["\r\n", "\n", "mixed"])
def test_fill_touches_one_block_and_keeps_each_line_ending(eol: str) -> None:
    text = _read()
    if eol == "\n":
        text = text.replace("\r\n", "\n")
    elif eol == "mixed":  # the second block's lines end in LF, the first's stay CRLF
        cut = text.index("(syn002)")
        text = text[:cut] + text[cut:].replace("\r\n", "\n")
    fills = [Fill("Strengths", "text", "Clear.\nSound."), Fill("Overall Merit", "choice", "2"),
             Fill("Reviewer Expertise", "choice", "Expert"),
             Fill("Send me a copy by email?", "confirm", True)]  # fmt: skip
    out = fill(text, "syn001", fills)
    first, second = (b.start for b in parse(text))
    head = "".join(text.splitlines(keepends=True)[: first + 1])
    tail = "".join(text.splitlines(keepends=True)[second:])
    assert out.startswith(head) and out.endswith(tail)  # headers and the other block as given
    ours = out[len(head) : len(out) - len(tail)]
    assert "\r\nyes\r\n" in ours or "\nyes\n" in ours
    # The rule closing the block is not an option: ticking the last question leaves it.
    assert ours.rstrip().endswith("//" + "-" * 78)
    assert "\n2. BORDERLINE" in ours and "\n//1. REJECT" in ours
    lone_lf = len(re.findall(r"(?<!\r)\n", ours))
    assert lone_lf == (0 if eol != "\n" else ours.count("\n"))
    assert fill(out, "syn001", fills) == out
    unticked = fill(out, "syn001", [Fill("Send me a copy by email?", "confirm", False)])
    assert unticked.count("//yes") == 2
