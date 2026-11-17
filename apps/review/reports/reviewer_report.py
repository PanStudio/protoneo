"""The ``reviewer_report`` template: a program committee review, written in the reviewer's voice.

Sections come from the program's review form. Every text question becomes one section
that carries the venue's own wording, so the result pastes into the venue's system field
by field. A program without a form gets the four sections most venue forms share. The
writer produces prose only (rule 7): the offline form exporter copies every rating from
the ledger decisions, and the Decisions table comes from the bindings.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from apps.review.programs import Program, ReviewForm
from apps.review.reports.author_report import (
    EVIDENCE_RULES,
    PROSE_RULES,
    WRITER_ID,
    WRITER_ROLE,
    report_bindings,
)
from protoneo.sdk import Lineup, ParticipantSpec, ReportTemplate, SectionSpec

__all__ = ["REVIEWER_REPORT", "reviewer_report_template", "strengths_only"]

REVIEWER_REPORT = "reviewer_report"
MAX_WORDS = 600
OPTIONAL_WORDS = 150
OPTIONAL_NOTE = (
    "\n\nThis question is optional. Answer only what it asks, in a few sentences, and do "
    "not repeat what the other sections of the review already say."
)

WRITER_PERSONA = (
    "You write a program committee member's review of a submission, in the first person, as "
    "that reviewer. Address the authors unless the section says it is for the committee only. "
    "Point to the paper's sections, figures, tables or short quoted phrases so the authors "
    "can find each point. Never put event IDs or span IDs in "
    "the text; attach the evidence as citations instead. The reviewer holds one view and "
    "signs every word as their own. Where the record shows disagreement, write it as your "
    'own uncertainty ("I am not certain whether...") and say what evidence would settle '
    "it; never settle an open dispute in the record in either direction. The source "
    'describes some figures in words; refer to the figure itself ("Fig. 3 '
    'appears to show..."), never to a description of it. No section, including remarks for '
    "the committee only, may mention other reviewers, a panel, a deliberation or "
    "discussion, a vote, a split, a range of scores, a correction to the review, models, "
    "tooling or how the review was prepared."
) + EVIDENCE_RULES + PROSE_RULES

# A form that asks no question about weaknesses still needs the reasons behind its rating,
# or the review is all praise under a middling score. The first other text question
# carries them; with none, each strength states the limits the record attaches to it.
CARRIER_NOTE = (
    "\n\nThis is the only place the review states the weaknesses behind your rating, so "
    "state them here, most consequential first. For each, say what the paper claims, where "
    "it falls short (section, figure, table or number), why that matters, and the smallest "
    "change that would settle it."
)
STRENGTHS_ONLY_NOTE = (
    "\n\nThe form asks for no weaknesses. Keep each strength to what the paper shows, and "
    "state in the same point any limit the record attaches to it, so the review agrees "
    "with your rating."
)
_PRAISE = re.compile(r"strength|positive aspect", re.I)
_CRITIQUE = re.compile(
    r"weak|concern|limitation|critic|negative|shortcoming|improve|problem|flaw", re.I
)

_INCLUDE = [
    "decisions", "notes:tag=synthesis", "cruxes", "claims:tag=strength",
    "claims:tag=weakness", "claims:tag=suggestion",
]  # fmt: skip
# An optional question needs the assessment and what stayed open, not every claim again.
_OPTIONAL_INCLUDE = ["decisions", "notes:tag=synthesis", "cruxes"]

_DEFAULT_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("strengths", "Strengths",
     "List the paper's genuine strengths, each tied to where the paper shows it."),
    ("weaknesses", "Weaknesses",
     "State the weaknesses that bear on the assessment, most consequential first. For each, "
     "say why it matters for the claim and the smallest change that would address it."),
    ("detailed", "Detailed comments",
     "Explain the assessment criterion by criterion with the technical detail behind it, "
     "without stating any score."),
    ("committee", "Comments for the committee",
     "For the committee only: how firm the assessment is, which questions stayed open "
     "and what would settle them, and anything the authors should not see."),
)  # fmt: skip


def _venue_note(program: Program) -> str:
    venue = program.venue
    if venue is None or not venue.assessment_aspects:
        return ""
    aspects = "; ".join(venue.assessment_aspects)
    return f"\n\n{venue.name} asks reviewers to assess: {aspects}."


class _Row(NamedTuple):
    sid: str
    title: str
    text: str
    required: bool

    @property
    def praise(self) -> bool:
        return bool(_PRAISE.search(f"{self.title} {self.text}")) and not self.critique

    @property
    def critique(self) -> bool:
        return bool(_CRITIQUE.search(f"{self.title} {self.text}"))


def _carrier(rows: list[_Row]) -> _Row | None:
    """The optional question that must carry the weaknesses behind the rating: one that
    asks for them, else the first that is not about strengths. ``None`` when a required
    question already carries every claim, or when the form has only strengths."""
    if any(r.required and r.critique for r in rows):
        return None
    if asks := [r for r in rows if r.critique]:
        return asks[0]
    if any(r.required and not r.praise for r in rows):
        return None
    return next((r for r in rows if not r.praise), None)


def _rows(form: ReviewForm | None) -> list[_Row]:
    if form is None:
        return [_Row(sid, title, text, True) for sid, title, text in _DEFAULT_SECTIONS]
    return [
        _Row(f.ref or f.field_id, f.question, f.instructions or f.question, f.required)
        for f in form.fields
        if f.kind == "text" and f.source == "section"
    ]


def strengths_only(form: ReviewForm | None) -> bool:
    """Whether every question the review writes asks for strengths, so the limits behind
    its rating can only go inside them."""
    rows = _rows(form)
    return bool(rows) and all(r.praise for r in rows)


def _sections(program: Program) -> list[SectionSpec]:
    note = _venue_note(program)
    rows = _rows(program.review_form)
    carrier = _carrier(rows)
    critique = not strengths_only(program.review_form)

    # The venue's assessment aspects shape the review itself. An optional question such
    # as remarks for the committee only takes what it asks for, or it becomes a second
    # copy of the review, unless it is the only place the weaknesses can go.
    def spec(row: _Row) -> SectionSpec:
        full = row.required or row is carrier
        extra = note if row.required else ""
        if row is carrier:
            extra += CARRIER_NOTE
        elif not row.required:
            extra = OPTIONAL_NOTE
        elif row.praise and not critique:
            extra += STRENGTHS_ONLY_NOTE
        return SectionSpec(
            section_id=row.sid, title=row.title, instructions=row.text.strip() + extra,
            required=row.required, max_words=MAX_WORDS if full else OPTIONAL_WORDS,
            include=list(_INCLUDE if full else _OPTIONAL_INCLUDE),
        )  # fmt: skip

    return [spec(r) for r in rows]


def reviewer_report_template(program: Program, lineup: Lineup) -> ReportTemplate:
    """The reviewer report for ``program``, written by the lineup's report writer."""
    binding = lineup.resolve(WRITER_ROLE)
    writer = ParticipantSpec(
        participant_id=WRITER_ID, kind="ai", role="Reviewer", persona=WRITER_PERSONA,
        model=binding.route, inference=binding.inference, capabilities={"write"},
        tags={"role_id": "report_writer", "lineup_role": WRITER_ROLE},
    )  # fmt: skip
    return ReportTemplate(
        template_id=REVIEWER_REPORT, audience="reviewer", title=f"Review: {program.name}",
        sections=_sections(program), bindings=report_bindings(program), writer=writer,
    )  # fmt: skip
