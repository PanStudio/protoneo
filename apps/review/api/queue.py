"""Program queue routes, mounted at ``/api/v1/apps/review``.

    POST /programs/{id}/packets/scan    import the packet folders not yet known
    POST /programs/{id}/packets/upload  the same from a browser folder upload
    GET  /programs/{id}/queue           one row per paper with its stage and next action
    POST /programs/{id}/queue/start     queue panels for ready papers; they run one at a time
    POST /programs/{id}/queue/retry     redo what failed for one paper
    GET  /queue/overview                programs with packets, their rows, those needing you; jobs
    GET  /queue/details?job_id=...      run, stances and worksheet standing of many jobs
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from starlette.datastructures import UploadFile

from apps.review.api.jobs import JobView, list_job_views
from apps.review.api.uploads import relative_parts, save_upload, upload_limit
from apps.review.programs.store import ProgramStore
from apps.review.queue.details import MAX_DETAIL_JOBS, PaperDetails, paper_details
from apps.review.queue.items import QueueOverview, QueueView, queue_overview, queue_view
from apps.review.queue.packets import PacketStore, ScanReport, packets_root
from apps.review.queue.scheduler import QueueScheduler
from apps.review.report_worker import ReportWorker
from protoneo.sdk import KernelContext

__all__ = ["queue_router"]

_MAX_UPLOAD_FILES = 3000
_OVERVIEW_JOBS = 100


class PapersOverview(QueueOverview):
    jobs: list[JobView]
    """The newest jobs, as ``GET /jobs`` lists them; Papers merges them with the rows."""


class StartBody(BaseModel):
    submission_ids: list[str]


class RetryBody(BaseModel):
    submission_id: str


class SkippedStart(BaseModel):
    submission_id: str
    reason: str


class StartView(BaseModel):
    queued: list[str]
    skipped: list[SkippedStart]


async def _store_folder(
    ctx: KernelContext, program_id: str, uploads: list[UploadFile]
) -> None:
    """Copy a browser folder into the packets directory, keeping each file's ``<key>/name``."""
    known = {p.packet_key for p in await PacketStore(ctx).for_program(program_id)}
    root = packets_root(ctx, program_id)
    for upload in uploads:
        parts = relative_parts(upload.filename)
        if parts is None or len(parts) < 2:
            continue
        key, name = parts[-2], parts[-1]
        wanted = (f"{key}.pdf", f"{key}_review.txt", f"{key}_details.pdf")
        if key in known or name not in wanted:
            continue
        (root / key).mkdir(parents=True, exist_ok=True)
        await save_upload(upload, root / key / name, upload_limit())


def queue_router(
    ctx: KernelContext, worker: ReportWorker, scheduler: QueueScheduler
) -> APIRouter:
    router = APIRouter(tags=["review"])

    @router.post("/programs/{program_id}/packets/scan")
    async def scan(program_id: str) -> ScanReport:
        return await scheduler.scan(program_id)

    @router.post("/programs/{program_id}/packets/upload")
    async def upload(program_id: str, request: Request) -> ScanReport:
        """Upload a folder of packet folders (file names carry ``<key>/<file>``), then scan."""
        await ProgramStore(ctx).get(program_id)
        async with request.form(max_files=_MAX_UPLOAD_FILES, max_fields=8) as form:
            files = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
            if not files:
                raise HTTPException(422, "multipart field 'files' needs at least one file")
            await _store_folder(ctx, program_id, files)
        return await scheduler.scan(program_id)

    @router.get("/programs/{program_id}/queue")
    async def queue(program_id: str) -> QueueView:
        return await queue_view(ctx, worker, program_id)

    @router.post("/programs/{program_id}/queue/start")
    async def start(program_id: str, body: StartBody) -> StartView:
        result = await scheduler.enqueue(program_id, body.submission_ids)
        return StartView(
            queued=result.queued, skipped=[SkippedStart(**asdict(s)) for s in result.skipped]
        )

    @router.post("/programs/{program_id}/queue/retry")
    async def retry(program_id: str, body: RetryBody) -> QueueView:
        await scheduler.retry(program_id, body.submission_id)
        return await queue_view(ctx, worker, program_id)

    @router.get("/queue/overview")
    async def overview() -> PapersOverview:
        """Everything Papers, its badge and the waiting list read, in one request."""
        rows = await queue_overview(ctx, worker)
        jobs = await list_job_views(ctx, worker, _OVERVIEW_JOBS)
        return PapersOverview(programs=rows.programs, needs_you=rows.needs_you, jobs=jobs)

    @router.get("/queue/details")
    async def details(
        job_id: Annotated[list[str], Query(min_length=1, max_length=MAX_DETAIL_JOBS)],
    ) -> PaperDetails:
        """What each job's Papers row shows, for many jobs in one read."""
        return await paper_details(ctx, job_id)

    return router
