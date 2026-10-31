"""Job routes, mounted at ``/api/v1/apps/review``.

    GET  /policy-warning       the venue-policy warning to acknowledge (P-04)
    POST /jobs                 launch a review (201)
    GET  /jobs?limit=          jobs, newest first
    GET  /jobs/{id}            one job with its run status and reports
    POST /jobs/{id}/report     build a report of a completed run (202): the role's report
                               by default, or ``template_id``, another one the program lists

A job builds one report on completion, the one its role reads (``report_template``:
``reviewer_report`` for a reviewer, else ``author_report``). ``reports`` lists every
report the program offers with its state and per-section progress; ``report`` is the
latest revision of the role's report. ``status`` is the run status until the run
completes; then ``reporting`` while the role's report is being built, ``completed`` once
it exists, or ``report_failed`` with ``report_error``. A build cut off by a server stop is
``report_failed`` with ``report_error`` ``interrupted``. Rebuilding a failed or partial
report keeps its finished sections.
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from apps.review.jobs import (
    VENUE_POLICY,
    JobStore,
    LaunchRequest,
    PolicyWarning,
    launch,
    reports_expected,
)
from apps.review.orchestrate import program_for_run, role_reports
from apps.review.programs import JobRole, PolicyAck, Program, ReviewJob
from apps.review.report_worker import ReportWorker
from apps.review.reports import TEMPLATES, template_for
from protoneo.sdk import Conflict, KernelContext, NotFound, Report, RunSpec

__all__ = [
    "BuildRequest",
    "DecisionBrief",
    "JobView",
    "ReportRef",
    "ReportState",
    "SectionState",
    "jobs_router",
]


class ReportRef(BaseModel):
    report_id: str
    template_id: str
    revision: int
    status: str
    created_at: str


SectionProgress = Literal["pending", "writing", "done", "edited", "failed"]
ReportProgress = Literal["not_built", "building", "completed", "partial", "edited", "failed"]


class SectionState(BaseModel):
    section_id: str
    title: str
    status: SectionProgress


class ReportState(BaseModel):
    """One report the program offers, built or not, with its section progress."""

    template_id: str
    title: str
    role_report: bool
    """The report the job's role reads; it builds when the run completes."""
    status: ReportProgress
    report_id: str | None = None
    revision: int = 0
    created_at: str | None = None
    error: str | None = None
    sections: list[SectionState] = []


class BuildRequest(BaseModel):
    template_id: str | None = None
    """A report the program lists; the role's report when omitted."""


class DecisionBrief(BaseModel):
    """One criterion decision copied from the latest report (rule 7)."""

    criterion_id: str
    title: str
    value: bool | float | int | str | None
    label: str | None


class JobView(BaseModel):
    job_id: str
    submission_id: str
    program_id: str
    role: JobRole
    run_id: str
    title: str
    source_ids: list[str]
    policy_ack: PolicyAck | None
    created_at: str
    status: str
    run_status: str
    stop_reason: str | None
    run_error: str | None
    ensemble_id: str | None
    """Set when the job runs k panels; ``run_id`` is the first panel's run."""
    report_template: str | None
    """The template of the role's report, or None when the program lists no report."""
    report: ReportRef | None
    report_error: str | None
    reports: list[ReportState] = []
    decisions: list[DecisionBrief] = []


def _decisions(structured: dict[str, Any], order: list[str]) -> list[DecisionBrief]:
    raw = structured.get("decisions")
    if not isinstance(raw, dict):
        return []
    out = []
    rank = {cid: i for i, cid in enumerate(order)}
    for cid, d in sorted(raw.items(), key=lambda kv: rank.get(kv[0], len(order))):
        if not isinstance(d, dict) or d.get("status") != "decided":
            continue
        value = d.get("value")
        out.append(DecisionBrief(
            criterion_id=str(cid), title=str(d.get("title") or cid),
            value=value if isinstance(value, int | float | str) else None,
            label=d.get("label") if isinstance(d.get("label"), str) else None,
        ))  # fmt: skip
    return out


def _ref(report: Report | None) -> ReportRef | None:
    if report is None:
        return None
    return ReportRef(
        report_id=report.report_id, template_id=report.template_id, revision=report.revision,
        status=report.status, created_at=report.created_at,
    )  # fmt: skip


def _report_state(
    ctx: KernelContext, program: Program, template_id: str, latest: Report | None,
    *, role_report: bool, building: bool,
) -> ReportState:  # fmt: skip
    """``latest`` as a ReportState. Sections a build has not reached are pending, and the
    next one is ``writing`` while a build runs. A build that has not committed its first
    section yet shows every section pending, not the previous revision's."""
    if ctx.lineup is not None:
        planned = template_for(template_id, program, ctx.lineup).sections
        titles = [(s.section_id, s.title) for s in planned]
    else:
        titles = [(s.section_id, s.title) for s in (latest.sections if latest else [])]
    current = latest is not None and (not building or latest.status == "building")
    written = {s.section_id: s.status for s in latest.sections} if latest and current else {}
    sections: list[SectionState] = []
    for sid, title in titles:
        status: SectionProgress = written.get(sid, "pending")
        if building and status == "pending" and all(x.status != "writing" for x in sections):
            status = "writing"
        sections.append(SectionState(section_id=sid, title=title, status=status))
    progress: ReportProgress = (
        "building" if building else latest.status if latest is not None else "not_built"
    )
    return ReportState(
        template_id=template_id, title=template_id.replace("_", " ").capitalize(),
        role_report=role_report, status=progress,
        report_id=latest.report_id if latest else None, revision=latest.revision if latest else 0,
        created_at=latest.created_at if latest else None,
        error=latest.error if latest and not building else None, sections=sections,
    )  # fmt: skip


async def job_view(ctx: KernelContext, worker: ReportWorker, job: ReviewJob) -> JobView:
    submission = await JobStore(ctx).submission(job.submission_id)
    run = await ctx.store.runs.get(job.run_id)
    if run is None:
        raise NotFound(f"run {job.run_id} of job {job.job_id} not found")
    spec = RunSpec.model_validate(run.spec)
    program = await program_for_run(ctx, spec)
    role_template = next(iter(role_reports(program, spec)), None)
    listed = [t for t in program.reports if t in TEMPLATES]
    latest = {t: await ctx.reports.latest(job.run_id, t) for t in listed}
    building = worker.building_templates(job.run_id)
    role_only = [role_template] if role_template else []
    in_build = set() if building is None else set(building or role_only)
    states = [
        _report_state(
            ctx, program, t, latest[t], role_report=t == role_template, building=t in in_build
        )
        for t in listed
    ]
    mine = latest.get(role_template) if role_template else None
    status, error = run.status, None
    if run.status == "completed" and await reports_expected(ctx, spec):
        error = worker.error(job.run_id)
        if role_template in in_build:
            status, error = "reporting", None
        elif mine is not None and mine.status == "failed":
            status, error = "report_failed", error or mine.error or "failed"
        elif mine is not None and mine.status != "building":
            status = "completed"
        else:
            status = "report_failed" if error else "reporting"
    shown = mine or next((r for r in latest.values() if r is not None), None)
    return JobView(
        **job.model_dump(), title=submission.title, source_ids=submission.source_ids,
        status=status, run_status=run.status, stop_reason=run.stop_reason, run_error=run.error,
        ensemble_id=run.ensemble_id, report_template=role_template, report=_ref(mine),
        report_error=error, reports=states,
        decisions=[] if shown is None else _decisions(
            shown.structured, [str(c.get("criterion_id")) for c in run.spec.get("criteria", [])]
        ),
    )  # fmt: skip


def jobs_router(ctx: KernelContext, worker: ReportWorker) -> APIRouter:
    router = APIRouter()
    ensembles: set[asyncio.Task[object]] = set()

    @router.get("/policy-warning")
    async def policy_warning() -> PolicyWarning:
        return VENUE_POLICY

    @router.post("/jobs", status_code=201)
    async def create_job(body: LaunchRequest) -> JobView:
        job = await launch(ctx, body)
        view = await job_view(ctx, worker, job)
        if view.ensemble_id is not None:
            task = asyncio.create_task(ctx.ensembles.run(view.ensemble_id, concurrency=1))
            ensembles.add(task)
            task.add_done_callback(ensembles.discard)
        return view

    @router.get("/jobs")
    async def list_jobs(limit: int = Query(100, ge=1, le=1000)) -> list[JobView]:
        return [await job_view(ctx, worker, job) for job in await JobStore(ctx).list(limit)]

    @router.get("/jobs/{job_id}")
    async def get_job(job_id: str) -> JobView:
        return await job_view(ctx, worker, await JobStore(ctx).get(job_id))

    @router.post("/jobs/{job_id}/report", status_code=202)
    async def build_report(job_id: str, body: BuildRequest | None = None) -> JobView:
        job = await JobStore(ctx).get(job_id)
        run = await ctx.store.runs.get(job.run_id)
        if run is None or run.status != "completed":
            state = "missing" if run is None else run.status
            raise Conflict(f"run {job.run_id} is {state}; only a completed run has a report")
        program = await program_for_run(ctx, RunSpec.model_validate(run.spec))
        wanted = body.template_id if body is not None else None
        if not program.reports:
            raise Conflict(f"program {job.program_id!r} lists no report")
        if wanted is not None and wanted not in program.reports:
            raise Conflict(f"program {job.program_id!r} offers {program.reports}, not {wanted!r}")
        if worker.building_templates(job.run_id) is not None:
            raise Conflict(f"a report of run {job.run_id} is already being built")
        worker.schedule(job.run_id, wanted)
        return await job_view(ctx, worker, job)

    return router
