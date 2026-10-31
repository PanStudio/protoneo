"""The ``author_report`` template: what an author needs before submitting or revising.

Structured fields are bound from the record (D-17, I-10): the kernel decision
and stance distribution of every program criterion, four deliberation
metrics, and the cruxes, weaknesses and strengths as event lists. The writer
produces prose only; the Decisions table is rendered from the bindings.
"""

from __future__ import annotations

from apps.review.programs import Program
from protoneo.sdk import FieldBinding, Lineup, ParticipantSpec, ReportTemplate, SectionSpec

__all__ = ["AUTHOR_REPORT", "WRITER_ID", "WRITER_ROLE", "author_report_template", "report_bindings"]

AUTHOR_REPORT = "author_report"
WRITER_ROLE = "report_writer"
WRITER_ID = "p_report_writer"

WRITER_PERSONA = (
    "You write the report an author reads after a panel reviewed their work. Be direct, "
    "specific and constructive. Ground every statement in the panel record or the source: "
    "cite the ledger event IDs you rely on, and quote the source word for word when you "
    "point at a passage. Report disagreement as disagreement; never average it away."
)

_METRICS = (
    "herding_index",
    "citation_verification_rate",
    "evidence_backed_change_ratio",
    "total_changes",
)

_SECTIONS: tuple[tuple[str, str, int, list[str], str], ...] = (
    (
        "forecast", "Decision forecast", 250, ["decisions", "cruxes"],
        "Explain what the panel's decisions mean for this work and how firm they are. The "
        "numbers appear in the Decisions table; refer to criteria by name and describe the "
        "direction and the spread of the panel's stances in words. Name the few issues that "
        "move the outcome most.",
    ),
    (
        "cruxes", "Unresolved disagreements", 300, ["cruxes", "stance_history"],
        "List each disagreement the panel did not resolve. For each, state both positions, "
        "who holds them, and the specific evidence or experiment that would settle it. If "
        "there are none, say so in one sentence.",
    ),
    (
        "revision_plan", "Revision plan", 350, ["claims:tag=weakness", "cruxes"],
        "Give a prioritized list of concrete revisions. Tie each item to the weakness or crux "
        "it addresses by event ID, say what to change and where, and put the changes that "
        "most affect the decisions first.",
    ),
    (
        "strengths", "Strengths", 250, ["claims:tag=strength"],
        "Summarize what the panel found strong, each point anchored to a quoted passage of "
        "the source.",
    ),
    (
        "weaknesses", "Weaknesses", 350, ["claims:tag=weakness"],
        "Summarize the weaknesses the panel raised, most severe first, each anchored to a "
        "quoted passage of the source. Say which ones other panelists challenged.",
    ),
)  # fmt: skip


def report_bindings(program: Program) -> list[FieldBinding]:
    """Decisions and distributions of every criterion, four metrics, and the event lists."""
    out: list[FieldBinding] = []
    for c in program.criteria:
        cid = c.criterion_id
        out.append(FieldBinding(field=f"decisions.{cid}", source="decision", ref=cid))
        out.append(FieldBinding(field=f"distributions.{cid}", source="distribution", ref=cid))
    out += [FieldBinding(field=f"metrics.{m}", source="metric", ref=m) for m in _METRICS]
    out += [
        FieldBinding(field="lists.cruxes", source="event_list", ref="cruxes"),
        FieldBinding(field="lists.weaknesses", source="event_list", ref="claims:tag=weakness"),
        FieldBinding(field="lists.strengths", source="event_list", ref="claims:tag=strength"),
    ]
    return out


def author_report_template(program: Program, lineup: Lineup) -> ReportTemplate:
    """The author report for ``program``, written by the lineup's report writer."""
    binding = lineup.resolve(WRITER_ROLE)
    writer = ParticipantSpec(
        participant_id=WRITER_ID, kind="ai", role="Report writer", persona=WRITER_PERSONA,
        model=binding.route, inference=binding.inference, capabilities={"write"},
        tags={"role_id": "report_writer", "lineup_role": WRITER_ROLE},
    )  # fmt: skip
    sections = [
        SectionSpec(
            section_id=sid, title=title, instructions=text, max_words=words, include=include
        )
        for sid, title, words, include, text in _SECTIONS
    ]
    return ReportTemplate(
        template_id=AUTHOR_REPORT, audience="author", title=f"Author report: {program.name}",
        sections=sections, bindings=report_bindings(program), writer=writer,
    )  # fmt: skip
