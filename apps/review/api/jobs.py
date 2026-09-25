"""Job routes, mounted at ``/api/v1/apps/review``.

    GET  /policy-warning       the venue-policy warning to acknowledge (P-04)
    POST /jobs                 launch a review (201)
    GET  /jobs?limit=          jobs, newest first
    GET  /jobs/{id}            one job with its run status and latest author report
    POST /jobs/{id}/report     rebuild the author report of a completed run (202)

``status`` is the run status until the run completes; then ``reporting``
while the author report is being built, ``completed`` once it exists, or
``report_failed`` with ``report_error``. A build cut off by a server stop is
``report_failed`` with ``report_error`` ``interrupted``.
"""

from __future__ import annotations

from typing import Any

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
from apps.review.programs import JobRole, PolicyAck, ReviewJob
from apps.review.report_worker import ReportWorker
from apps.review.reports.author_report import AUTHOR_REPORT
from protoneo.sdk import Conflict, KernelContext, NotFound, RunSpec

__all__ = ["DecisionBrief", "JobView", "ReportRef", "jobs_router"]


class ReportRef(BaseModel):
    report_id: str
    template_id: str
    revision: int
    status: str
    created_at: str


class DecisionBrief(BaseModel):
    """One criterion decision copied from the latest report (rule 7)."""

    criterion_id: str
    title: str
    value: float | int | str | None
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
    report: ReportRef | None
    report_error: str | None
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


async def job_view(ctx: KernelContext, worker: ReportWorker, job: ReviewJob) -> JobView:
    submission = await JobStore(ctx).submission(job.submission_id)
    run = await ctx.store.runs.get(job.run_id)
    if run is None:
        raise NotFound(f"run {job.run_id} of job {job.job_id} not found")
    latest = await ctx.reports.latest(job.run_id, AUTHOR_REPORT)
    report = None if latest is None else ReportRef(
        report_id=latest.report_id, template_id=latest.template_id, revision=latest.revision,
        status=latest.status, created_at=latest.created_at,
    )  # fmt: skip
    status, error = run.status, None
    if run.status == "completed" and await reports_expected(ctx, RunSpec.model_validate(run.spec)):
        error = worker.error(job.run_id)
        if worker.building(job.run_id):
            status, error = "reporting", None
        elif latest is not None and latest.status == "failed":
            status, error = "report_failed", error or latest.error or "failed"
        elif latest is not None and latest.status != "building":
            status = "completed"
        else:
            status = "report_failed" if error else "reporting"
    return JobView(
        **job.model_dump(), title=submission.title, source_ids=submission.source_ids,
        status=status, run_status=run.status, stop_reason=run.stop_reason, run_error=run.error,
        report=report, report_error=error,
        decisions=[] if latest is None else _decisions(
            latest.structured, [str(c.get("criterion_id")) for c in run.spec.get("criteria", [])]
        ),
    )  # fmt: skip


def jobs_router(ctx: KernelContext, worker: ReportWorker) -> APIRouter:
    router = APIRouter()

    @router.get("/policy-warning")
    async def policy_warning() -> PolicyWarning:
        return VENUE_POLICY

    @router.post("/jobs", status_code=201)
    async def create_job(body: LaunchRequest) -> JobView:
        return await job_view(ctx, worker, await launch(ctx, body))

    @router.get("/jobs")
    async def list_jobs(limit: int = Query(100, ge=1, le=1000)) -> list[JobView]:
        return [await job_view(ctx, worker, job) for job in await JobStore(ctx).list(limit)]

    @router.get("/jobs/{job_id}")
    async def get_job(job_id: str) -> JobView:
        return await job_view(ctx, worker, await JobStore(ctx).get(job_id))

    @router.post("/jobs/{job_id}/report", status_code=202)
    async def rebuild_report(job_id: str) -> JobView:
        job = await JobStore(ctx).get(job_id)
        run = await ctx.store.runs.get(job.run_id)
        if run is None or run.status != "completed":
            state = "missing" if run is None else run.status
            raise Conflict(f"run {job.run_id} is {state}; only a completed run has a report")
        if not await reports_expected(ctx, RunSpec.model_validate(run.spec)):
            raise Conflict(f"program {job.program_id!r} lists no author report")
        worker.schedule(job.run_id)
        return await job_view(ctx, worker, job)

    return router
