"""The ``adr_review`` report: an ADR-style write-up of what the panel decided and why.

Decisions, distributions and the cost, risk and dispute lists are bound from the record
(rule 7); the writer produces section prose only.
"""

from __future__ import annotations

from apps.decision.program import CHOICE, SUPPORTED, DecisionProgram
from protoneo.sdk import FieldBinding, Lineup, ParticipantSpec, ReportTemplate, SectionSpec

__all__ = ["ADR_REPORT", "WRITER_ID", "adr_template"]

ADR_REPORT = "adr_review"
WRITER_ID = "p_report_writer"

WRITER_PERSONA = (
    "You write the review of a decision record in the style of an architecture decision "
    "record. State what the panel found, plainly. Quote the source word for word when you "
    "point at a passage. Report disagreement as disagreement and never invent figures."
)

_SECTIONS: tuple[tuple[str, str, int, list[str], str], ...] = (
    (
        "decision", "Decision", 220, ["decisions", "cruxes"],
        "Say which option the panel's evidence favors and whether the record supports the "
        "option it chose. The values are in the Decisions table; describe them in words, "
        "with how firm the panel was.",
    ),
    (
        "costs", "Costs and risks the record understates", 300,
        ["claims:tag=cost", "claims:tag=risk", "claims:tag=inconsistency"],
        "List each cost or risk the record leaves out or understates, largest first. Quote "
        "the passage that shows it and say how it changes the comparison of options.",
    ),
    (
        "options", "Options considered", 300, ["claims", "decisions"],
        "For each option, give the strongest argument made for it and the strongest "
        "objection that survived, each anchored to a quote.",
    ),
    (
        "open", "Open questions", 200, ["cruxes", "stance_history"],
        "List the disagreements the panel did not settle and the evidence that would settle "
        "each. If there are none, say so in one sentence.",
    ),
)  # fmt: skip


def bindings() -> list[FieldBinding]:
    out: list[FieldBinding] = []
    for cid in (CHOICE, SUPPORTED):
        out.append(FieldBinding(field=f"decisions.{cid}", source="decision", ref=cid))
        out.append(FieldBinding(field=f"distributions.{cid}", source="distribution", ref=cid))
    out += [
        FieldBinding(field="metrics.citation_verification_rate", source="metric",
                     ref="citation_verification_rate"),
        FieldBinding(field="lists.costs", source="event_list", ref="claims:tag=cost"),
        FieldBinding(field="lists.risks", source="event_list", ref="claims:tag=risk"),
        FieldBinding(field="lists.cruxes", source="event_list", ref="cruxes"),
    ]  # fmt: skip
    return out


def adr_template(program: DecisionProgram, lineup: Lineup) -> ReportTemplate:
    binding = lineup.resolve(program.writer_lineup_role)
    writer = ParticipantSpec(
        participant_id=WRITER_ID, kind="ai", role="Report writer", persona=WRITER_PERSONA,
        model=binding.route, inference=binding.inference, capabilities={"write"},
        tags={"role_id": "report_writer", "lineup_role": program.writer_lineup_role},
    )  # fmt: skip
    sections = [
        SectionSpec(section_id=sid, title=title, instructions=text, max_words=words,
                    include=include)
        for sid, title, words, include, text in _SECTIONS
    ]  # fmt: skip
    return ReportTemplate(
        template_id=ADR_REPORT, audience="decision owner", title=f"Decision review: {program.name}",
        sections=sections, bindings=bindings(), writer=writer,
    )  # fmt: skip
