"""The queue as the API serves it: facts read from records, then derived rows.

Stages come from ``stages.py``. Panel numbers come from the ledger (rule 7): the kernel's
closing decision when there is one, otherwise the lower median of the current stances, so
the row has the panel's reading as soon as assessments land.
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from apps.review.analysis.store import AnalysisStore
from apps.review.chair import CHAIR_ID
from apps.review.intake.submissions import SubmissionStore, ensure_compliance
from apps.review.orchestrate import program_for_run, role_reports
from apps.review.policy.contracts import MERIT_WORDS
from apps.review.programs import Program, ReviewJob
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
from protoneo.sdk import (
    Citation,
    Criterion,
    KernelContext,
    LedgerEvent,
    LedgerState,
    NotFound,
    RunSpec,
    TurnKind,
    reduce_ledger,
)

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
    return sorted(found, key=lambda d: not any(w in d.criterion_id for w in MERIT_WORDS))


def _your_scores(worksheet: Any, program: Program) -> list[YourScore]:
    """The reviewer's ratings on the venue form as scale values. A worksheet stores only the
    human's part (D-37), so a panel draft can never show up here as their score."""
    if worksheet is None or program.review_form is None:
        return []
    states = json.loads(worksheet["fields"]).get("states", {})
    scores = []
    for f in program.review_form.fields:
        answer = states.get(f.field_id, {}).get("value")
        if f.source == "criterion" and f.ref and f.values and answer in f.options:
            scores.append(YourScore(criterion_id=f.ref, value=f.values[f.options.index(answer)]))
    return scores


async def _ref(ctx: KernelContext, program_id: str) -> ProgramRef:
    program = await ProgramStore(ctx).get(program_id)
    return ProgramRef(
        program_id=program.program_id, name=program.name, kind=program.kind,
        status=program.status, packets_dir=str(packets_root(ctx, program_id)),
    )  # fmt: skip


def _counts(items: list[QueueItem]) -> dict[str, int]:
    counts = Counter(i.stage for i in items)
    return {**counts, "total": len(items), "needs_you": sum(i.needs_you for i in items)}


def _ledger_event_fast(row: Any) -> LedgerEvent:
    cites = [Citation.model_construct(**c) for c in row.citations]
    return LedgerEvent.model_construct(
        local_id=row.event_id, kind=row.kind, targets=row.targets, addressed_to=row.addressed_to,
        criterion_id=row.criterion_id, text=row.text, value=row.value, confidence=row.confidence,
        citations=cites, tags=row.tags, ext=row.ext, run_id=row.run_id, seq=row.seq,
        event_id=row.event_id, turn_id=row.turn_id, speaker=row.speaker,
        verification=row.verification, created_at=datetime.fromisoformat(row.created_at),
    )


async def _batch_report_status(
    ctx: KernelContext, worker: ReportWorker, run_id: str, program: Program, spec: RunSpec,
    rep_rows: dict[tuple[str, str], Any],
) -> tuple[ReportStatus, str | None]:
    template = next(iter(role_reports(program, spec)), None)
    if template is None:
        return "done", None
    if worker.building(run_id):
        return "building", None
    row = rep_rows.get((run_id, template))
    if row is not None and row.status == "failed":
        rep = await ctx.reports.get(row.report_id)
        return "failed", rep.error or worker.error(run_id)
    if row is not None and row.status != "building":
        return "done", None
    error = worker.error(run_id)
    return ("failed", error) if error else ("building", None)


async def _load_program_batch(
    ctx: KernelContext, packets: list[Packet], jobs: dict[str, ReviewJob]
) -> dict[str, Any]:
    sub_ids = [p.submission_id for p in packets]
    marks = ", ".join("?" for _ in sub_ids)
    sub_rows = await ctx.store.app(APP).fetchall(
        f"SELECT submission_id, title, source_ids, compliance FROM app_review_submissions "
        f"WHERE submission_id IN ({marks})",
        sub_ids,
    )
    subs = {str(r["submission_id"]): r for r in sub_rows}
    src_ids = list(dict.fromkeys(json.loads(r["source_ids"])[0] for r in sub_rows))
    run_ids = list(dict.fromkeys(j.run_id for j in jobs.values()))
    smarks = ", ".join("?" for _ in src_ids) if src_ids else "''"
    srcs, ana_rows, runs, gates, rep_rows, ledgers = await asyncio.gather(
        ctx.store.sources.get_many(src_ids),
        ctx.store.app(APP).fetchall(
            f"SELECT source_id, status, json_extract(body, '$.error') AS error "
            f"FROM app_review_analysis WHERE source_id IN ({smarks})",
            src_ids,
        ) if src_ids else asyncio.sleep(0, result=[]),
        ctx.store.runs.get_many(run_ids),
        ctx.store.turns.statuses_for_runs(
            run_ids, participant_id=CHAIR_ID, kind=TurnKind.MODERATE.value
        ),
        ctx.store.reports.latest_for_runs(run_ids),
        ctx.store.ledger.read_many(run_ids, compact=True),
    )
    ana = {str(r["source_id"]): (str(r["status"]), r["error"]) for r in ana_rows}
    return {
        "subs": subs, "srcs": srcs, "ana": ana, "runs": runs,
        "gates": gates, "reps": rep_rows, "ledgers": ledgers,
    }


async def _enrich_job_item(
    ctx: KernelContext,
    worker: ReportWorker,
    job: ReviewJob,
    ws: Any,
    batch: dict[str, Any],
    caches: tuple[dict[str, RunSpec], dict[str, Program]],
    fields: dict[str, Any],
    default_updated: str,
) -> tuple[list[PanelDecision], list[YourScore], str | None, str]:
    spec_cache, prog_cache = caches
    fields |= {"job_id": job.job_id, "worksheet_status": ws["status"] if ws is not None else None}
    run = batch["runs"].get(job.run_id)
    decisions: list[PanelDecision] = []
    scores: list[YourScore] = []
    started, updated = None, default_updated
    if run is not None:
        started = run.started_at
        updated = run.finished_at or run.started_at or job.created_at
        g_stats = batch["gates"].get(job.run_id, set())
        fields |= {
            "run_status": run.status, "run_error": run.error, "stop_reason": run.stop_reason,
            "gate_open": "awaiting_human" in g_stats, "gate_answered": "accepted" in g_stats,
        }
        if run.spec_hash not in spec_cache:
            spec_cache[run.spec_hash] = RunSpec.model_validate(run.spec)
        spec = spec_cache[run.spec_hash]
        pkey = json.dumps(spec.meta.get("program") or spec.meta.get("program_id"), sort_keys=True)
        if pkey not in prog_cache:
            prog_cache[pkey] = await program_for_run(ctx, spec)
        prog = prog_cache[pkey]
        if run.status == "completed":
            r_stat, r_err = await _batch_report_status(
                ctx, worker, job.run_id, prog, spec, batch["reps"]
            )
            fields |= {"report_status": r_stat, "report_error": r_err}
        if run.status != "created":
            judges = [
                pt.participant_id for pt in spec.participants if "adjudicate" in pt.capabilities
            ]
            evs = (_ledger_event_fast(r) for r in batch["ledgers"].get(job.run_id, []))
            decisions = _panel_decisions(spec, reduce_ledger(evs, adjudicators=judges))
        scores = _your_scores(ws, prog)
    if ws is not None:
        updated = ws["updated_at"]
    return decisions, scores, started, updated


async def _program_items(
    ctx: KernelContext, worker: ReportWorker, program_id: str
) -> list[QueueItem]:
    packets = await PacketStore(ctx).for_program(program_id)
    if not packets:
        return []
    jobs, sheets = await asyncio.gather(latest_jobs(ctx, program_id), _worksheets(ctx))
    batch = await _load_program_batch(ctx, packets, jobs)
    caches: tuple[dict[str, RunSpec], dict[str, Program]] = ({}, {})
    items: list[QueueItem] = []
    for p in packets:
        sub_row = batch["subs"].get(p.submission_id)
        if sub_row is None:
            raise NotFound(f"no submission {p.submission_id!r}")
        src_id = str(json.loads(sub_row["source_ids"])[0])
        src = batch["srcs"].get(src_id)
        if src is None:
            raise NotFound(f"source {src_id!r} not found")
        title = str(sub_row["title"]) or src.title
        comp_done = sub_row["compliance"] is not None
        if not comp_done and src.status == "ready":
            sub_obj = await SubmissionStore(ctx).get(p.submission_id)
            comp_done = (await ensure_compliance(ctx, sub_obj)) is not None
        a_status, a_error = batch["ana"].get(src_id, ("none", None))
        job = jobs.get(p.submission_id)
        ws = sheets.get(job.job_id) if job else None
        fields: dict[str, Any] = {
            "source_status": src.status, "source_error": src.error,
            "analysis_status": a_status, "analysis_error": a_error, "compliance_done": comp_done,
        }
        decisions: list[PanelDecision] = []
        scores: list[YourScore] = []
        started: str | None = None
        updated = p.created_at
        if job is not None:
            decisions, scores, started, updated = await _enrich_job_item(
                ctx, worker, job, ws, batch, caches, fields, p.created_at
            )
        facts = PaperFacts(**fields)
        stage = stage_of(facts)
        failure = failure_of(facts)
        act = next_action(stage, facts, p.submission_id)
        items.append(QueueItem(
            submission_id=p.submission_id, program_id=p.program_id, packet_key=p.packet_key,
            title=title, track=p.track, stage=stage, needs_you=needs_you(stage),
            next_action=Action(kind=act.kind, label=act.label, href=act.href),
            job_id=job.job_id if job else None, decisions=decisions, your_scores=scores,
            started_at=started, updated_at=updated, error=failure[1] if failure else None,
        ))  # fmt: skip
    return items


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
