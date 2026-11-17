"""What a judge's audit changes: a disposition for every finding and one bounded repair.

A finding whose own excerpt or source quote failed the check is rejected. A finding the
judge could not check, such as a figure value, is accepted with that limit. A grounded
major finding of a kind the writer can fix (an error, an unsupported or unentailed
statement, an overclaim, a disproportionate demand, a leak, boilerplate or repetition)
sends only the sections it names back to the writer once, with the findings attached;
every other section, every protected section, the ratings and the citations carry over.
The judge then reads the new revision once. A finding the repair removed and the recheck
did not raise again is corrected; anything else stays unresolved for the reviewer, and
the recheck's own findings are never repaired. There is no loop.
"""

from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Callable, Sequence
from typing import Literal

from apps.review.judge import (
    JUDGE_PHASE,
    Disposition,
    JudgeFinding,
    Judgment,
    judge_report,
)
from apps.review.programs import Program
from apps.review.reports import template_for
from apps.review.reports.reviewer_report import REVIEWER_REPORT
from protoneo.sdk import (
    KernelContext,
    Lineup,
    Report,
    ReportTemplate,
    RunRecord,
    Span,
    strip_markers,
    verify_quote,
)

__all__ = ["REPAIRABLE", "amend", "audit_report", "dispose", "repair_plan", "unresolved"]

REPAIRABLE = frozenset({
    "factual_error", "unsupported", "unentailed", "overclaim", "disproportionate",
    "panel_leak", "boilerplate", "redundant",
})  # fmt: skip
_SECTION = "section:"


def _in(excerpt: str, body: str) -> bool:
    text = excerpt.strip(" .…\"'")
    whole = Span(source_id="review", span_id="review", seq=0, kind="text", text=body)
    return bool(text) and verify_quote(text, whole) == "verified"


def _home(f: JudgeFinding, report: Report) -> str | None:
    """The section a finding is about: where its excerpt is, else the one it names."""
    done = [s for s in report.sections if s.status in ("done", "edited")]
    for s in done:
        if f.review_excerpt and _in(f.review_excerpt, strip_markers(s.body_md)):
            return s.section_id
    named = f.section.strip().lower()
    return next((s.section_id for s in done if s.title.strip().lower() == named), None)


def repair_plan(judgment: Judgment, report: Report) -> dict[str, list[int]]:
    """Section id to the indexes of the findings a repair of that section should fix:
    grounded, major, of a fixable kind, in a section no person has edited."""
    plan: dict[str, list[int]] = {}
    for i, f in enumerate(judgment.findings):
        if not (f.grounded and f.severity == "major" and f.type in REPAIRABLE):
            continue
        home = _home(f, report)
        if home is not None and _SECTION + home not in report.protected_fields:
            plan.setdefault(home, []).append(i)
    return plan


def _settled(f: JudgeFinding, after: Report | None, home: str | None,
             recheck: Judgment | None) -> bool:  # fmt: skip
    """The repaired section no longer holds the excerpt, and the recheck raised no grounded
    finding of the same kind there."""
    if after is None or home is None or recheck is None or recheck.status != "completed":
        return False
    section = after.section(home)
    if section is None or _in(f.review_excerpt, strip_markers(section.body_md)):
        return False
    again = [g for g in recheck.findings
             if g.grounded and g.type == f.type and _home(g, after) == home]  # fmt: skip
    return not again


def dispose(
    judgment: Judgment, report: Report, plan: dict[str, list[int]],
    after: Report | None = None, recheck: Judgment | None = None,
) -> list[Disposition]:  # fmt: skip
    """A disposition for every finding of ``judgment``, an audit of ``report``."""
    repaired = {i: sid for sid, idx in plan.items() for i in idx}
    out = []
    for i, f in enumerate(judgment.findings):
        home = repaired.get(i) or _home(f, report)
        status, note = _status(f, home, report)
        if i in repaired:
            ok = _settled(f, after, home, recheck)
            status = "corrected" if ok else "unresolved"
            note = ("rewritten in the repair and not raised again by the recheck" if ok
                    else "the repair did not settle it; the reviewer decides")  # fmt: skip
        out.append(Disposition(finding=i, status=status, note=note, section_id=home))
    return out


Status = Literal["corrected", "accepted", "rejected", "unresolved"]


def _status(f: JudgeFinding, home: str | None, report: Report) -> tuple[Status, str]:
    if f.excerpt_found is False:
        return "rejected", "its excerpt is not in the review"
    if f.quote_status in ("unverified", "missing_span"):
        return "rejected", "its source quote is not in the span it names"
    if f.type == "missed_issue" and f.quote_status != "verified":
        return "rejected", "it names no passage of the paper that shows the issue"
    if f.type == "cannot_verify":
        return "accepted", "the auditor could not check this with what it received"
    if home is not None and _SECTION + home in report.protected_fields:
        return "unresolved", "the section is the reviewer's own text"
    if f.severity == "minor":
        return "accepted", "minor; left to the reviewer"
    return "unresolved", "the reviewer decides"


def _repair_template(
    template: ReportTemplate, report: Report, judgment: Judgment, plan: dict[str, list[int]]
) -> ReportTemplate:
    sections = []
    for spec in template.sections:
        if spec.section_id not in plan:
            sections.append(spec)
            continue
        old = report.section(spec.section_id)
        lines = [_line(judgment.findings[i]) for i in plan[spec.section_id]]
        extra = (
            "\n\nAn audit of the previous version of this section found these problems:\n"
            + "\n".join(lines)
            + "\nRevise the section to fix each problem the record and the source support. "
            "If a finding is wrong, keep that text. Change nothing else: keep every other "
            "point, the technical detail and the evidence, and do not add new criticism."
            f"\n\nPrevious version:\n{strip_markers(old.body_md) if old else ''}"
        )
        sections.append(spec.model_copy(update={"instructions": spec.instructions + extra}))
    return template.model_copy(update={"sections": sections})


def _line(f: JudgeFinding) -> str:
    where = f' The paper: "{f.source_quote}" ({f.span}).' if f.source_quote else ""
    return f'- {f.type}: "{f.review_excerpt}" {f.explanation}{where}'


async def audit_report(
    ctx: KernelContext, record: RunRecord, report: Report, spans: list[Span], venue: str,
    program: Program, lineup: Lineup, publish: Callable[..., None] | None = None,
) -> tuple[Judgment, Judgment | None]:  # fmt: skip
    """Judge ``report``, repair the sections a grounded major finding names once, recheck
    once, and record a disposition for every finding of both audits."""
    form = program.review_form
    first = await judge_report(ctx, record, report, spans, venue, form)
    if first.status != "completed":
        return first, None
    plan = repair_plan(first, report)
    after: Report | None = None
    recheck: Judgment | None = None
    if plan:
        template = _repair_template(
            template_for(REVIEWER_REPORT, program, lineup), report, first, plan
        )
        keep = [s.section_id for s in template.sections if s.section_id not in plan]
        after = await ctx.reports.build(
            record.run.run_id, template, spans=spans, on_event=publish, keep=keep
        )
        if after.status == "completed":
            recheck = await judge_report(ctx, record, after, spans, venue, form)
            if recheck.status == "completed":
                recheck.dispositions = dispose(recheck, after, {})
                await amend(ctx, record.run.run_id, recheck)
    first.dispositions = dispose(first, report, plan, after, recheck)
    first.repaired_to = after.revision if after is not None else None
    await amend(ctx, record.run.run_id, first)
    return first, recheck


async def amend(ctx: KernelContext, run_id: str, judgment: Judgment) -> None:
    """Store ``judgment`` on its judge turn, keeping the turn's prompt, usage and timing."""
    turn_id = "t_" + hashlib.sha256(f"judge:{judgment.report_id}".encode()).hexdigest()[:16]
    row = await ctx.store.turns.get(run_id, turn_id)
    if row is None or row.phase != JUDGE_PHASE:
        return
    async with ctx.store.tx() as tx:
        await ctx.store.turns.upsert(
            tx, dataclasses.replace(row, output=judgment.model_dump(mode="json"))
        )


def unresolved(judgment: Judgment) -> Sequence[JudgeFinding]:
    """The major findings a reviewer still has to weigh."""
    open_ = {d.finding for d in judgment.dispositions if d.status == "unresolved"}
    return [f for i, f in enumerate(judgment.findings) if i in open_ and f.severity == "major"]
