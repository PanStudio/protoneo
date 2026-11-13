"""The ``reviewer_report`` template: a program committee review, written in the reviewer's voice.

Sections come from the program's review form. Every text question becomes one section
that carries the venue's own wording, so the result pastes into the venue's system field
by field. A program without a form gets the four sections most venue forms share. The
writer produces prose only (rule 7): the offline form exporter copies every rating from
the ledger decisions, and the Decisions table comes from the bindings.
"""

from __future__ import annotations

from apps.review.programs import Program
from apps.review.reports.author_report import WRITER_ID, WRITER_ROLE, report_bindings
from protoneo.sdk import Lineup, ParticipantSpec, ReportTemplate, SectionSpec

__all__ = ["REVIEWER_REPORT", "reviewer_report_template"]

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
    "Be specific and actionable: point to the paper's sections, figures, tables or short "
    "quoted phrases, and say what would fix each problem. Never put event IDs or span IDs in "
    "the text; attach the evidence as citations instead. The reviewer holds one view and "
    "signs every word as their own. Where the record shows disagreement, write it as your "
    'own uncertainty ("I am not certain whether...") and say what evidence would settle '
    'it. The source describes some figures in words; refer to the figure itself ("Fig. 3 '
    'appears to show..."), never to a description of it. No section, including remarks for '
    "the committee only, may mention other reviewers, a panel, a deliberation or "
    "discussion, a vote, a split, a range of scores, a correction to the review, models, "
    "tooling or how the review was prepared."
)

_INCLUDE = ["decisions", "cruxes", "claims:tag=strength", "claims:tag=weakness"]
# An optional question needs the assessment and what stayed open, not every claim again.
_OPTIONAL_INCLUDE = ["decisions", "cruxes"]

_DEFAULT_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("strengths", "Strengths",
     "List the paper's genuine strengths, each tied to where the paper shows it."),
    ("weaknesses", "Weaknesses",
     "List the major weaknesses, most severe first. For each, say why it matters and what "
     "evidence, experiment or change would address it."),
    ("detailed", "Detailed comments",
     "Give a detailed, actionable review that justifies the assessment criterion by "
     "criterion, without stating any score."),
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


def _sections(program: Program) -> list[SectionSpec]:
    note = _venue_note(program)
    form = program.review_form
    if form is None:
        rows = [(sid, title, text, True) for sid, title, text in _DEFAULT_SECTIONS]
    else:
        rows = [
            (f.ref or f.field_id, f.question, f.instructions or f.question, f.required)
            for f in form.fields
            if f.kind == "text" and f.source == "section"
        ]
    # The venue's assessment aspects shape the review itself. An optional question such
    # as remarks for the committee only takes what it asks for, or it becomes a second
    # copy of the review.
    return [
        SectionSpec(
            section_id=sid, title=title,
            instructions=text.strip() + (note if required else OPTIONAL_NOTE),
            required=required, max_words=MAX_WORDS if required else OPTIONAL_WORDS,
            include=list(_INCLUDE if required else _OPTIONAL_INCLUDE),
        )
        for sid, title, text, required in rows
    ]  # fmt: skip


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
