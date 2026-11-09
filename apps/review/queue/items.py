"""The queue as the API serves it: facts read from records, then derived rows.

Stages come from ``stages.py``. Panel numbers come from the ledger (rule 7): the kernel's
closing decision when there is one, otherwise the lower median of the current stances, so
the row has the panel's reading as soon as assessments land.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from pydantic import BaseModel

from apps.review.analysis.store import AnalysisStore
from apps.review.chair import CHAIR_ID
from apps.review.intake.submissions import SubmissionStore, ensure_compliance
from apps.review.orchestrate import program_for_run, role_reports
from apps.review.programs import ReviewJob
from apps.review.programs.store import ProgramStore
from apps.review.queue.packets import Packet, PacketStore, packets_root
from apps.review.queue.stages import (
    ActionKind,
    PaperFacts,
    ReportStatus,
    Stage,
    failure_of,
    needs_you,
    next_action,
    stage_of,
)
from apps.review.report_worker import ReportWorker
from protoneo.sdk import Criterion, KernelContext, LedgerState, RunSpec, TurnKind

__all__ = [
    "Action",
    "PanelDecision",
    "ProgramRef",
    "QueueItem",
    "QueueOverview",
    "QueueProgram",
    "QueueView",
    "YourScore",
    "facts_of",
    "job_of",
    "latest_jobs",
    "queue_overview",
    "queue_view",
]

APP = "review"
_MERIT_WORDS = ("merit", "overall")

Value = bool | float | int | str | None


class Action(BaseModel):
    kind: ActionKind
    label: str
    href: str | None


class PanelDecision(BaseModel):
    criterion_id: str
    title: str
    value: Value
    label: str | None
    spread: float | None
    """Highest minus lowest current stance, on an ordered numeric scale with two or more."""
    decided: bool
    """True when the value is the run's closing decision, False while it is the median."""
    scale_min: float | None
    scale_max: float | None


class YourScore(BaseModel):
    criterion_id: str
    value: Value


class QueueItem(BaseModel):
    submission_id: str
    program_id: str
    packet_key: str
    title: str
    track: str | None
    stage: Stage
    needs_you: bool
    next_action: Action
    job_id: str | None
    decisions: list[PanelDecision]
    your_scores: list[YourScore]
    started_at: str | None
    updated_at: str
    error: str | None


class ProgramRef(BaseModel):
    program_id: str
    name: str
    kind: str
    status: str
    packets_dir: str


class QueueView(BaseModel):
    program: ProgramRef
    counts: dict[str, int]
    items: list[QueueItem]


class QueueProgram(BaseModel):
    program: ProgramRef
    counts: dict[str, int]


class QueueOverview(BaseModel):
    programs: list[QueueProgram]
    needs_you: list[QueueItem]


async def latest_jobs(ctx: KernelContext, program_id: str) -> dict[str, ReviewJob]:
    """The newest job of each submission of ``program_id``."""
    rows = await ctx.store.app(APP).fetchall(
        "SELECT * FROM app_review_jobs WHERE program_id = ? ORDER BY created_at, job_id",
        (program_id,),
    )
    return {r["submission_id"]: job_of(r) for r in rows}


def job_of(row: Any) -> ReviewJob:
    return ReviewJob.model_validate({k: row[k] for k in row.keys() if k != "policy_ack"})


async def _worksheets(ctx: KernelContext) -> dict[str, Any]:
    rows = await ctx.store.app(APP).fetchall("SELECT * FROM app_review_worksheets")
    return {r["job_id"]: r for r in rows}


async def _report_status(
    ctx: KernelContext, worker: ReportWorker, run_id: str, spec: RunSpec
) -> tuple[ReportStatus, str | None]:
    """The role's report as ``JobView`` reports it. A program listing none has nothing to wait
    for."""
    program = await program_for_run(ctx, spec)
    template = next(iter(role_reports(program, spec)), None)
    if template is None:
        return "done", None
    if worker.building(run_id):
        return "building", None
    latest = await ctx.reports.latest(run_id, template)
    if latest is not None and latest.status == "failed":
        return "failed", latest.error or worker.error(run_id)
    if latest is not None and latest.status != "building":
        return "done", None
    error = worker.error(run_id)
    return ("failed", error) if error else ("building", None)


async def facts_of(
    ctx: KernelContext,
    worker: ReportWorker,
    submission_id: str,
    source_id: str,
    job: ReviewJob | None,
    worksheet: Any,
) -> PaperFacts:
    source = await ctx.sources.get(source_id)
    analysis = await AnalysisStore(ctx).get(source_id)
    submissions = SubmissionStore(ctx)
    compliance = await submissions.compliance(submission_id)
    if compliance is None and source.status == "ready":
        compliance = await ensure_compliance(ctx, await submissions.get(submission_id))
    base = PaperFacts(
        source_status=source.status, source_error=source.error,
        analysis_status=analysis.status if analysis else "none",
        analysis_error=analysis.error if analysis else None,
        compliance_done=compliance is not None,
    )  # fmt: skip
    if job is None:
        return base
    return await _job_facts(ctx, worker, base, job, worksheet)


async def _job_facts(
    ctx: KernelContext, worker: ReportWorker, base: PaperFacts, job: ReviewJob, worksheet: Any
) -> PaperFacts:
    run = await ctx.store.runs.get(job.run_id)
    fields: dict[str, Any] = {
        "job_id": job.job_id,
        "worksheet_status": worksheet["status"] if worksheet is not None else None,
    }
    if run is not None:
        fields |= {"run_status": run.status, "run_error": run.error,
                   "stop_reason": run.stop_reason}  # fmt: skip
        turns = await ctx.store.turns.list_for_run(job.run_id)
        gates = [
            t for t in turns
            if t.participant_id == CHAIR_ID and t.kind == TurnKind.MODERATE.value
        ]  # fmt: skip
        fields["gate_open"] = any(t.status == "awaiting_human" for t in gates)
        fields["gate_answered"] = any(t.status == "accepted" for t in gates)
        if run.status == "completed":
            status, error = await _report_status(
                ctx, worker, job.run_id, RunSpec.model_validate(run.spec)
            )
            fields |= {"report_status": status, "report_error": error}
    return PaperFacts(**{**base.__dict__, **fields})


def _lower_median(values: list[float]) -> float:
    return sorted(values)[(len(values) - 1) // 2]


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _decision_of(c: Criterion, decided: dict[str, Any], state: LedgerState) -> PanelDecision | None:
    stances = [e.value for e in state.current_stances(c.criterion_id).values()]
    final = decided.get(c.criterion_id)
    if not stances and final is None:
        return None
    numbers = [float(v) for v in stances if _is_number(v)]
    numeric = bool(numbers) and len(numbers) == len(stances)
    value: Value = final.value if final is not None else None
    if value is None and numeric:
        value = _lower_median(numbers)
    elif value is None and stances:
        value = Counter(stances).most_common(1)[0][0]
    scale = c.scale
    return PanelDecision(
        criterion_id=c.criterion_id, title=c.title, value=value,
        label=scale.label_for(value) if _is_number(value) else None,
        spread=max(numbers) - min(numbers) if numeric and len(numbers) > 1 else None,
        decided=final is not None, scale_min=scale.min, scale_max=scale.max,
    )  # fmt: skip


def _panel_decisions(spec: RunSpec, state: LedgerState) -> list[PanelDecision]:
    """The first entry is the row's headline: the criterion named for overall merit, else the
    first criterion."""
    decided = {
        e.criterion_id: e
        for e in state.events
        if e.kind == "decision" and e.speaker == "system" and e.criterion_id
    }
    found = [d for c in spec.criteria if (d := _decision_of(c, decided, state)) is not None]
    return sorted(found, key=lambda d: not any(w in d.criterion_id for w in _MERIT_WORDS))


def _your_scores(worksheet: Any, criteria: set[str]) -> list[YourScore]:
    """Scores the reviewer has entered. ``fields`` is keyed by field or criterion id, each
    entry a value or an object holding ``value``. Only criteria of the run count; text
    answers the panel drafted are not scores."""
    if worksheet is None:
        return []
    try:
        raw = json.loads(worksheet["fields"])
    except ValueError:
        return []
    entries = raw if isinstance(raw, list) else [{**v, "criterion_id": k} if isinstance(v, dict)
                                                 else {"criterion_id": k, "value": v}
                                                 for k, v in raw.items()]  # fmt: skip
    scores = []
    for e in entries:
        if isinstance(e, dict) and e.get("criterion_id") in criteria:
            value = e.get("value")
            if value not in (None, ""):
                scores.append(YourScore(criterion_id=e["criterion_id"], value=value))
    return scores


async def _item(
    ctx: KernelContext, worker: ReportWorker, packet: Packet, job: ReviewJob | None, sheets: Any
) -> QueueItem:
    submissions = SubmissionStore(ctx)
    submission = await submissions.get(packet.submission_id)
    worksheet = sheets.get(job.job_id) if job is not None else None
    facts = await facts_of(
        ctx, worker, packet.submission_id, submission.source_ids[0], job, worksheet
    )
    stage = stage_of(facts)
    failure = failure_of(facts)
    action = next_action(stage, facts, packet.submission_id)
    decisions, scores, started, updated = [], [], None, packet.created_at
    if job is not None:
        run = await ctx.store.runs.get(job.run_id)
        if run is not None:
            started = run.started_at
            updated = run.finished_at or run.started_at or job.created_at
            spec = RunSpec.model_validate(run.spec)
            if run.status != "created":
                decisions = _panel_decisions(spec, (await ctx.runs.state(job.run_id)).ledger)
            scores = _your_scores(worksheet, {c.criterion_id for c in spec.criteria})
        if worksheet is not None:
            updated = worksheet["updated_at"]
    return QueueItem(
        submission_id=packet.submission_id, program_id=packet.program_id,
        packet_key=packet.packet_key, title=submission.title, track=packet.track, stage=stage,
        needs_you=needs_you(stage),
        next_action=Action(kind=action.kind, label=action.label, href=action.href),
        job_id=job.job_id if job else None, decisions=decisions, your_scores=scores,
        started_at=started, updated_at=updated, error=failure[1] if failure else None,
    )  # fmt: skip


async def _ref(ctx: KernelContext, program_id: str) -> ProgramRef:
    program = await ProgramStore(ctx).get(program_id)
    return ProgramRef(
        program_id=program.program_id, name=program.name, kind=program.kind,
        status=program.status, packets_dir=str(packets_root(ctx, program_id)),
    )  # fmt: skip


def _counts(items: list[QueueItem]) -> dict[str, int]:
    counts = Counter(i.stage for i in items)
    return {**counts, "total": len(items), "needs_you": sum(i.needs_you for i in items)}


async def _program_items(
    ctx: KernelContext, worker: ReportWorker, program_id: str
) -> list[QueueItem]:
    packets = await PacketStore(ctx).for_program(program_id)
    jobs = await latest_jobs(ctx, program_id)
    sheets = await _worksheets(ctx)
    return [await _item(ctx, worker, p, jobs.get(p.submission_id), sheets) for p in packets]


async def queue_view(ctx: KernelContext, worker: ReportWorker, program_id: str) -> QueueView:
    program = await _ref(ctx, program_id)
    items = await _program_items(ctx, worker, program_id)
    return QueueView(program=program, counts=_counts(items), items=items)


async def queue_overview(ctx: KernelContext, worker: ReportWorker) -> QueueOverview:
    """Every program with packets, and the rows across them that need the human."""
    programs, waiting = [], []
    for program_id in await PacketStore(ctx).program_ids():
        items = await _program_items(ctx, worker, program_id)
        programs.append(QueueProgram(program=await _ref(ctx, program_id), counts=_counts(items)))
        waiting += [i for i in items if i.needs_you]
    return QueueOverview(programs=programs, needs_you=waiting)
