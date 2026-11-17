"""The ``author_report`` template: what an author needs before submitting or revising.

Structured fields are bound from the record (D-17, I-10): the kernel decision
and stance distribution of every program criterion, four deliberation
metrics, and the cruxes, weaknesses and strengths as event lists. The writer
produces prose only; the Decisions table is rendered from the bindings.
"""

from __future__ import annotations

from apps.review.programs import Program
from protoneo.sdk import FieldBinding, Lineup, ParticipantSpec, ReportTemplate, SectionSpec

__all__ = [
    "AUTHOR_REPORT",
    "EVIDENCE_RULES",
    "PROSE_RULES",
    "WRITER_ID",
    "WRITER_ROLE",
    "author_report_template",
    "report_bindings",
]

AUTHOR_REPORT = "author_report"
WRITER_ROLE = "report_writer"
WRITER_ID = "p_report_writer"

# Both writers: what the record supports and how far each number reaches.
EVIDENCE_RULES = (
    " Keep each number's scope: the workload, setting and baseline it holds for, never "
    "stated as if it held for all. Leave out any number the record marks as not found in "
    "its quotes. When a weakness in the record qualifies a strength, such as an older or "
    "handicapped baseline, a result that holds for one workload, or a cost that rests on "
    "an assumed price, state the limit with the strength or leave the strength out. A ratio "
    "or speedup has two sides: take both from the source sentence that states it, not from a "
    "panelist's paraphrase, and when panelists give one number different sides, the source "
    "sentence decides. A competitor's gain over a baseline is not the system's gain over "
    "that competitor. Drop "
    "praise that would fit any paper. Before you state a result, read the setup, caption "
    "and footnotes the source gives for it and keep their limits with the number: a "
    "baseline older than, or configured unlike, the system it is compared with, a remote "
    "call against an in-process one, a structure the authors chose for the baseline, or a "
    "figure that rests on an assumed price. Read each quoted sentence to its end: when the "
    'source goes on with "but", "however" or "except", a claim must hold against the whole '
    "sentence, and a limit the authors name in prior work is their case for the work, not "
    "evidence against it. Never name the record, the ledger or its checks in the prose: say "
    "what the source states or leaves out. The chair's questions went to the panel, so never "
    "say the authors answered or ignored one."
)

# Both writers: how the review reads. Plain and technical, proportionate, and honest about
# what the record does and does not establish.
PROSE_RULES = (
    " Write like a knowledgeable colleague: plain sentences, the domain terms that earn "
    "their place, and the concrete details (numbers, sections, figures, tables) that let the "
    "author find each point. State each point early, then its technical basis and why it "
    "matters for the claim, then the smallest change that would address it. Credit specific "
    "contributions the record shows, such as a useful measurement, a difficult integration "
    "or a careful negative result, without ceremonial praise. Be direct about a demonstrated "
    "error, and state an uncertainty as an uncertainty, never as an accusation. Tell a "
    "limitation the work should state apart from a flaw it must fix. A further study, "
    "baseline or feature that the record marks optional is offered as optional or left out, "
    "never made a condition. Keep the authors' own caveats with the results they qualify, "
    "once. Where the record says something could not be checked, such as a value shown only "
    "in a figure, say it could not be checked rather than stating it as fact. Do not open "
    "with a stock summary sentence or close with generic praise, do not use bold labels or "
    "the same numbered template in every section, and do not fill a section to its word "
    "limit. Write about whether a claim is supported, not about what you would like to see. "
    "Follow the synthesis: leave out a concern it marks resolved or withdrawn, and keep one "
    "marked uncertain as an open question. The ratings are fixed in the record: explain them "
    "with the reasons the record gives, never invent a reason to fit a rating, and never "
    "soften a serious concern or harden a minor one to match one."
)

WRITER_PERSONA = (
    "You write the report an author reads after a panel reviewed their work. Be direct, "
    "specific and constructive. Ground every statement in the panel record or the source: "
    "cite the ledger event IDs you rely on, and quote the source word for word when you "
    "point at a passage. Report disagreement as disagreement; never average it away. Name "
    'panelists by the role the record shows, never by a label such as "Panelist B": the '
    "author sees no labels, and the ones inside panelists' text differ from view to view."
) + EVIDENCE_RULES + PROSE_RULES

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
        "revision_plan", "Revision plan", 350,
        ["notes:tag=synthesis", "claims:tag=weakness", "cruxes"],
        "Give a prioritized list of the revisions the assessment depends on. Tie each item "
        "to the weakness or crux it addresses by event ID, say what to change and where, and "
        "put the changes that most affect the decisions first. Leave optional extensions "
        "out, or list them last as optional.",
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
