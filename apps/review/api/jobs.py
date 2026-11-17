"""Job routes, mounted at ``/api/v1/apps/review``.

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
report keeps its finished sections. On ``GET /jobs/{id}``, a report the lineup's judge
audited carries the audit of its latest revision as ``judge``.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from apps.review.jobs import (
    JobStore,
    LaunchRequest,
    launch,
    reports_expected,
)
from apps.review.judge import Judgment, judgments
from apps.review.orchestrate import RunPrograms, program_for_run, role_reports
from apps.review.pinned import pinned, run_lineup
from apps.review.programs import JobRole, Program, ReviewJob
from apps.review.report_worker import ReportWorker
from apps.review.reports import TEMPLATES, template_for
from apps.review.worksheet.store import WorksheetStore
from protoneo.sdk import Conflict, KernelContext, Lineup, NotFound, Report, ReportSection, RunSpec

__all__ = [
    "BuildRequest",
    "DecisionBrief",
    "JobView",
    "ReportRef",
    "ReportState",
    "SectionState",
    "jobs_router",
    "list_job_views",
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
    judge: Judgment | None = None
    """The judge's audit of this revision, on a single job's view when the lineup judges."""


class BuildRequest(BaseModel):
    template_id: str | None = None
    """A report the program lists; the role's report when omitted."""


class DecisionBrief(BaseModel):
    """One criterion decision copied from the latest report (rule 7)."""

    criterion_id: str
    title: str
    value: bool | float | int | str | None
    label: str | None
    seats: dict[str, bool | float | int | str] = {}
    """Each seat's final stance on the criterion, by participant (rule 8)."""
    spread: float | None = None
    """Highest minus lowest seat stance on a numeric criterion with two or more seats."""


class JobView(BaseModel):
    job_id: str
    submission_id: str
    program_id: str
    role: JobRole
    run_id: str
    title: str
    source_ids: list[str]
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
    review_done: bool = False
    """The reviewer is through: the venue's form exported or, with no form to export, the
    review signed as it stands. Lists can then leave the paper out of what waits on you."""
    program_name: str = ""
    has_form: bool = False
    """The run's program has a venue review form, so the job's answers can fill it."""
    lineup: str | None = None
    """The lineup the job's writer, judge and report templates resolve from."""
    lineup_pinned: bool = True
    """False for a job launched before jobs kept their lineup: it resolves from the
    active lineup, which may not be the one its panel ran on."""


def _decisions(structured: dict[str, Any], order: list[str]) -> list[DecisionBrief]:
    raw = structured.get("decisions")
    if not isinstance(raw, dict):
        return []
    out = []
    rank = {cid: i for i, cid in enumerate(order)}
    shares = structured.get("distributions")
    shares = shares if isinstance(shares, dict) else {}
    for cid, d in sorted(raw.items(), key=lambda kv: rank.get(kv[0], len(order))):
        if not isinstance(d, dict) or d.get("status") != "decided":
            continue
        value = d.get("value")
        found = shares.get(cid)
        seats = {
            str(k): v for k, v in (found if isinstance(found, dict) else {}).items()
            if isinstance(v, bool | int | float | str)
        }  # fmt: skip
        out.append(DecisionBrief(
            criterion_id=str(cid), title=str(d.get("title") or cid),
            value=value if isinstance(value, int | float | str) else None,
            label=d.get("label") if isinstance(d.get("label"), str) else None,
            seats=seats, spread=_spread(list(seats.values())),
        ))  # fmt: skip
    return out


def _spread(values: list[Any]) -> float | None:
    numbers = [float(v) for v in values if isinstance(v, int | float) and not isinstance(v, bool)]
    if len(numbers) < 2 or len(numbers) != len(values):
        return None
    return max(numbers) - min(numbers)


def _ref(report: Report | None) -> ReportRef | None:
    if report is None:
        return None
    return ReportRef(
        report_id=report.report_id, template_id=report.template_id, revision=report.revision,
        status=report.status, created_at=report.created_at,
    )  # fmt: skip


class _Titles:
    """Each template's planned section titles under the lineup, built once per program
    in a read. Programs from RunPrograms are shared instances, so they key by identity."""

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._seen: dict[tuple[int, str, int], tuple[Program, Lineup, list[tuple[str, str]]]] = {}

    def planned(self, program: Program, template_id: str, spec: RunSpec) -> list[tuple[str, str]]:
        """Under the lineup the run launched with (``apps.review.pinned``)."""
        lineup = run_lineup(self._ctx, spec)
        if lineup is None:
            return []
        key = (id(program), template_id, id(lineup))
        seen = self._seen.get(key)
        if seen is None or seen[0] is not program or seen[1] is not lineup:
            sections = template_for(template_id, program, lineup).sections
            seen = (program, lineup, [(s.section_id, s.title) for s in sections])
            self._seen[key] = seen
        return seen[2]


def _report_state(
    ctx: KernelContext, program: Program, spec: RunSpec, template_id: str, latest: Report | None,
    *, role_report: bool, building: bool, judgment: Judgment | None = None,
    titled: _Titles | None = None,
) -> ReportState:  # fmt: skip
    """``latest`` as a ReportState. Sections a build has not reached are pending, and the
    next one is ``writing`` while a build runs. A build that has not committed its first
    section yet shows every section pending, not the previous revision's."""
    if run_lineup(ctx, spec) is not None:
        titles = (titled or _Titles(ctx)).planned(program, template_id, spec)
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
        judge=judgment if latest and judgment and judgment.report_id == latest.report_id
        else None,
    )  # fmt: skip


def _build_job_view(
    ctx: KernelContext,
    worker: ReportWorker,
    job: ReviewJob,
    title: str,
    source_ids: list[str],
    run: Any,
    spec: RunSpec,
    program: Program,
    latest: dict[str, Report | None],
    expected_reports: bool,
    judged: dict[str, Judgment] | None = None,
    review_done: bool = False,
    titled: _Titles | None = None,
) -> JobView:
    role_template = next(iter(role_reports(program, spec)), None)
    listed = [t for t in program.reports if t in TEMPLATES]
    building = worker.building_templates(job.run_id)
    role_only = [role_template] if role_template else []
    in_build = set() if building is None else set(building or role_only)
    titled = titled or _Titles(ctx)
    states = [
        _report_state(
            ctx,
            program,
            spec,
            t,
            latest.get(t),
            role_report=t == role_template,
            building=t in in_build,
            titled=titled,
            judgment=(judged or {}).get(t),
        )
        for t in listed
    ]
    mine = latest.get(role_template) if role_template else None
    status, error = run.status, None
    if run.status == "completed" and expected_reports:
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
        **job.model_dump(), title=title, source_ids=source_ids,
        status=status, run_status=run.status, stop_reason=run.stop_reason, run_error=run.error,
        ensemble_id=run.ensemble_id, report_template=role_template, report=_ref(mine),
        report_error=error, reports=states, review_done=review_done,
        program_name=program.name, has_form=program.review_form is not None,
        lineup=_lineup_name(ctx, spec), lineup_pinned=pinned(spec),
        decisions=[] if shown is None else _decisions(
            shown.structured, [str(c.get("criterion_id")) for c in run.spec.get("criteria", [])]
        ),
    )  # fmt: skip


def _lineup_name(ctx: KernelContext, spec: RunSpec) -> str | None:
    lineup = run_lineup(ctx, spec)
    return lineup.name if lineup is not None else None


async def job_view(ctx: KernelContext, worker: ReportWorker, job: ReviewJob) -> JobView:
    submission = await JobStore(ctx).submission(job.submission_id)
    run = await ctx.store.runs.get(job.run_id)
    if run is None:
        raise NotFound(f"run {job.run_id} of job {job.job_id} not found")
    spec = ctx.runs.spec(run)
    program = await program_for_run(ctx, spec)
    listed = [t for t in program.reports if t in TEMPLATES]
    latest = {t: await ctx.reports.latest(job.run_id, t) for t in listed}
    expected = await reports_expected(ctx, spec) if run.status == "completed" else False
    return _build_job_view(
        ctx, worker, job, submission.title, submission.source_ids, run, spec,
        program, latest, expected, await judgments(ctx, job.run_id),
        review_done=job.job_id in await WorksheetStore(ctx).finished([job.job_id]),
    )  # fmt: skip


def _report_from_completed_row(row: Any, titles: list[tuple[str, str]]) -> Report:
    sections = [
        ReportSection.model_construct(section_id=sid, title=title, markdown="", status="done")
        for sid, title in titles
    ]
    return Report.model_construct(
        report_id=row.report_id, run_id=row.run_id, template_id=row.template_id,
        revision=row.revision, status=row.status, body="", structured=row.structured,
        sections=sections, protected_fields=row.protected_fields,
        edited_by=row.edited_by, error=None, created_at=row.created_at,
    )


def _resolve_latest_reports(
    run_id: str,
    program: Program,
    spec: RunSpec,
    reps_by_key: dict[tuple[str, str], Report],
    rep_rows: dict[tuple[str, str], Any],
    titled: _Titles,
) -> dict[str, Report | None]:
    listed = [t for t in program.reports if t in TEMPLATES]
    latest: dict[str, Report | None] = {}
    for t in listed:
        if (run_id, t) in reps_by_key:
            latest[t] = reps_by_key[(run_id, t)]
        elif (row := rep_rows.get((run_id, t))) is not None:
            latest[t] = _report_from_completed_row(row, titled.planned(program, t, spec))
        else:
            latest[t] = None
    return latest


async def list_job_views(ctx: KernelContext, worker: ReportWorker, limit: int) -> list[JobView]:
    jobs = await JobStore(ctx).list(limit)
    if not jobs:
        return []
    sub_ids = list(dict.fromkeys(j.submission_id for j in jobs))
    run_ids = list(dict.fromkeys(j.run_id for j in jobs))
    marks = ", ".join("?" for _ in sub_ids)
    sub_rows, runs_by_id, rep_rows, done = await asyncio.gather(
        ctx.store.app("review").fetchall(
            f"SELECT submission_id, title, source_ids FROM app_review_submissions "
            f"WHERE submission_id IN ({marks})",
            sub_ids,
        ),
        ctx.store.runs.get_many(run_ids),
        ctx.store.reports.latest_for_runs(run_ids, structured_keys=["decisions", "distributions"]),
        WorksheetStore(ctx).finished([j.job_id for j in jobs]),
    )
    subs = {
        str(r["submission_id"]): (str(r["title"]), list(json.loads(r["source_ids"])))
        for r in sub_rows
    }
    untitled = [sids[0] for t, sids in subs.values() if not t and sids]
    srcs = await ctx.store.sources.get_many(untitled) if untitled else {}
    non_completed = [r for r in rep_rows.values() if r.status != "completed"]
    loaded_reps = await asyncio.gather(*(ctx.reports.get(r.report_id) for r in non_completed))
    reps_by_key = {(r.run_id, r.template_id): r for r in loaded_reps}
    programs, titled = RunPrograms(ctx), _Titles(ctx)
    out: list[JobView] = []
    for job in jobs:
        if job.submission_id not in subs:
            raise NotFound(f"no submission {job.submission_id!r}")
        title, source_ids = subs[job.submission_id]
        if not title and source_ids and source_ids[0] in srcs:
            title = srcs[source_ids[0]].title
        run = runs_by_id.get(job.run_id)
        if run is None:
            raise NotFound(f"run {job.run_id} of job {job.job_id} not found")
        spec = ctx.runs.spec(run)
        program = await programs.of(spec)
        latest = _resolve_latest_reports(job.run_id, program, spec, reps_by_key, rep_rows, titled)
        expected = bool(role_reports(program, spec)) if run.status == "completed" else False
        out.append(_build_job_view(
            ctx, worker, job, title, source_ids, run, spec, program, latest, expected,
            review_done=job.job_id in done, titled=titled,
        ))  # fmt: skip
    return out


def jobs_router(ctx: KernelContext, worker: ReportWorker) -> APIRouter:
    router = APIRouter()
    ensembles: set[asyncio.Task[object]] = set()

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
        return await list_job_views(ctx, worker, limit)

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
        program = await program_for_run(ctx, ctx.runs.spec(run))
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
