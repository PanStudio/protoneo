"""The cohort view of a batch: one row per submission, ranked, with calibration counts.

Every number comes from the run records: decisions and final stances from the ledger,
rates from the metrics. Uncertainty is the spread of the panel's final stances in one run
(ensembles, S2.09, will add an IQR across runs). Flags mark what a chair should look at:
a criterion where panelists ended two or more scale steps apart, or a run whose
citations did not verify well enough. ``compliance`` lists the flag of every intake check
the submission failed (``over_page_limit``, ``anonymity_leak``, ``incomplete_references``,
``missing_sections``); it is reported beside the decisions and never changes them. Ranking
orders completed runs by the rank criterion, then by the mean of the other ordered criteria
on their own scales, then by key.
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from typing import Any

from pydantic import BaseModel

from apps.review.batch import BatchStore
from apps.review.batch_runner import sync_items
from apps.review.intake.submissions import SubmissionStore
from apps.review.jobs import JobStore
from apps.review.orchestrate import program_for_run
from apps.review.pinned import run_lineup
from apps.review.programs.store import ProgramStore
from apps.review.summary import ReviewSummary, summarize
from protoneo.sdk import Criterion, KernelContext, ValidationFailed

__all__ = ["Cohort", "CohortRow", "build_cohort", "render_cohort", "to_csv"]

SPLIT_STEPS = 2
"""Final stances this many scale steps apart or more flag the criterion as split."""
MIN_CITATION_RATE = 0.9
"""Below this share of verified citations, a run is flagged ``low_evidence``."""


class CohortRow(BaseModel):
    item_key: str
    status: str
    rank: int | None = None
    title: str = ""
    job_id: str | None = None
    run_id: str | None = None
    error: str | None = None
    decisions: dict[str, Any] = {}
    labels: dict[str, str | None] = {}
    spread: dict[str, float | None] = {}
    unresolved_cruxes: int = 0
    open_cruxes: int = 0
    citation_rate: float | None = None
    herding_index: float | None = None
    flags: list[str] = []
    compliance: list[str] | None = None
    """Failed intake checks; None when the submission never reached intake."""


class Cohort(BaseModel):
    batch_id: str
    program_id: str
    label: str
    criteria: list[str]
    rank_by: str | None
    rows: list[CohortRow]
    calibration: dict[str, dict[str, int]]
    """Per criterion, how many completed submissions got each decision value."""


async def build_cohort(ctx: KernelContext, batch_id: str, *, rank_by: str | None = None) -> Cohort:
    store = BatchStore(ctx)
    batch = await store.get(batch_id)
    criteria = list((await ProgramStore(ctx).get(batch.program_id)).criteria)
    rows: list[CohortRow] = []
    for item in await sync_items(ctx, await store.items(batch_id)):
        row = CohortRow(
            item_key=item.item_key, status=item.status, job_id=item.job_id, run_id=item.run_id,
            error=item.error,
            compliance=await _compliance(ctx, item.job_id),
        )  # fmt: skip
        if item.run_id is not None and item.status == "completed":
            record = await ctx.runs.record(item.run_id)
            criteria = list((await program_for_run(ctx, record.spec)).criteria)
            row = _row(row, summarize(record, run_lineup(ctx, record.spec)), record.spec.criteria)
        rows.append(row)
    ordered = [c for c in criteria if c.scale.ordered]
    key = rank_by or (ordered[0].criterion_id if ordered else None)
    if key is not None and key not in {c.criterion_id for c in ordered}:
        raise ValidationFailed(f"cannot rank by {key!r}: not an ordered criterion of the program")
    ranked = _rank(rows, ordered, key)
    return Cohort(
        batch_id=batch_id, program_id=batch.program_id, label=batch.label,
        criteria=[c.criterion_id for c in criteria], rank_by=key, rows=ranked,
        calibration=_calibration(ranked, criteria),
    )  # fmt: skip


async def _compliance(ctx: KernelContext, job_id: str | None) -> list[str] | None:
    if job_id is None:
        return None
    job = await JobStore(ctx).get(job_id)
    result = await SubmissionStore(ctx).compliance(job.submission_id)
    return None if result is None else result.flags


def _row(row: CohortRow, s: ReviewSummary, criteria: list[Criterion]) -> CohortRow:
    steps = {c.criterion_id: c.scale.step or 1 for c in criteria}
    spread = {d.criterion_id: _spread(list(d.distribution.values())) for d in s.decisions}
    flags = [
        f"split:{cid}"
        for cid, gap in spread.items()
        if gap is not None and gap >= SPLIT_STEPS * float(steps.get(cid, 1))
    ]
    if s.citation_rate is not None and s.citation_rate < MIN_CITATION_RATE:
        flags.append("low_evidence")
    return row.model_copy(
        update={
            "title": s.title, "decisions": {d.criterion_id: d.value for d in s.decisions},
            "labels": {d.criterion_id: d.label for d in s.decisions}, "spread": spread,
            "unresolved_cruxes": len(s.unresolved_cruxes), "open_cruxes": len(s.open_cruxes),
            "citation_rate": s.citation_rate, "herding_index": s.herding_index, "flags": flags,
        }
    )  # fmt: skip


def _spread(values: list[Any]) -> float | None:
    numbers = [float(v) for v in values if isinstance(v, int | float) and not isinstance(v, bool)]
    if numbers and len(numbers) == len(values):
        return max(numbers) - min(numbers)
    return None if not values else float(len({str(v) for v in values}) - 1)


def _norm(c: Criterion, value: Any) -> float | None:
    lo, hi = c.scale.min, c.scale.max
    if not isinstance(value, int | float) or lo is None or hi is None or hi == lo:
        return None
    return (float(value) - float(lo)) / (float(hi) - float(lo))


def _rank(rows: list[CohortRow], ordered: list[Criterion], key: str | None) -> list[CohortRow]:
    done = [r for r in rows if r.status == "completed" and key in r.decisions]
    rest = sorted((r for r in rows if r not in done), key=lambda r: r.item_key)
    others = [c for c in ordered if c.criterion_id != key]

    def score(r: CohortRow) -> tuple[float, float, str]:
        primary = r.decisions.get(key or "")
        norms = [n for c in others if (n := _norm(c, r.decisions.get(c.criterion_id))) is not None]
        mean = sum(norms) / len(norms) if norms else 0.0
        return (-float(primary or 0), -mean, r.item_key)

    out = [r.model_copy(update={"rank": i + 1}) for i, r in enumerate(sorted(done, key=score))]
    return out + rest


def _calibration(rows: list[CohortRow], criteria: list[Criterion]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for c in criteria:
        counts = Counter(
            str(r.decisions[c.criterion_id])
            for r in rows
            if r.status == "completed" and r.decisions.get(c.criterion_id) is not None
        )
        out[c.criterion_id] = dict(sorted(counts.items()))
    return out


def to_csv(cohort: Cohort) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    head = ["rank", "submission", "title", "status"]
    for cid in cohort.criteria:
        head += [cid, f"{cid}_label", f"{cid}_spread"]
    head += ["unresolved_cruxes", "open_cruxes", "citation_rate", "herding_index", "flags",
             "compliance", "run_id", "error"]  # fmt: skip
    w.writerow(head)
    for r in cohort.rows:
        line: list[Any] = [r.rank or "", r.item_key, r.title, r.status]
        for cid in cohort.criteria:
            line += [_cell(r.decisions.get(cid)), r.labels.get(cid) or "", _cell(r.spread.get(cid))]
        line += [r.unresolved_cruxes, r.open_cruxes, _cell(r.citation_rate)]
        line += [_cell(r.herding_index), " ".join(r.flags), _compliance_cell(r.compliance)]
        line += [r.run_id or "", r.error or ""]
        w.writerow(line)
    return buf.getvalue()


def _compliance_cell(flags: list[str] | None) -> str:
    if flags is None:
        return ""
    return " ".join(flags) or "ok"


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    return round(value, 3) if isinstance(value, float) else value


def render_cohort(cohort: Cohort) -> str:
    """A terminal table: rank, submission, decisions, cruxes and flags."""
    cols = cohort.criteria
    lines = [f"Cohort {cohort.batch_id} ({cohort.label}), ranked by {cohort.rank_by or 'n/a'}"]
    lines.append("  ".join(["rank", "submission".ljust(14), *(c[:14].ljust(14) for c in cols),
                            "cruxes", "compliance".ljust(24), "flags"]))  # fmt: skip
    for r in cohort.rows:
        cells = [str(_cell(r.decisions.get(c, "-")))[:14].ljust(14) for c in cols]
        status = " ".join(r.flags) if r.status == "completed" else f"{r.status}: {r.error or ''}"
        checks = (_compliance_cell(r.compliance) or "-").ljust(24)
        lines.append("  ".join([str(r.rank or "-").ljust(4), r.item_key[:14].ljust(14), *cells,
                                str(r.unresolved_cruxes).ljust(6), checks, status]))  # fmt: skip
    lines.append("Calibration (decision value: submissions):")
    for cid, counts in cohort.calibration.items():
        lines.append(f"  {cid}: " + (", ".join(f"{v}: {n}" for v, n in counts.items()) or "none"))
    return "\n".join(lines)
