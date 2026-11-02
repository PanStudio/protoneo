"""Submission routes, mounted at ``/api/v1/apps/review``.

    POST /programs/{id}/submissions    multipart ``files`` (one or more), optional ``title``
                                       → the submission with its sources parsing (201)
    GET  /submissions/{id}             the submission, its source statuses and compliance
    GET  /submissions/{id}/compliance  the compliance result; 409 while a source parses

Uploads stream to a private temporary folder and are parsed in the background.
The same file uploaded twice reuses its source, since sources are keyed by
content. Compliance runs on the first read after every source is ready and is
stored with the submission; ``POST /jobs`` with the ``submission_id`` launches its
review.
"""

from __future__ import annotations

import shutil
import tempfile
from functools import partial
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.datastructures import UploadFile

from apps.review.analysis import analysis_worker
from apps.review.api.uploads import client_name, save_upload, upload_limit
from apps.review.intake.compliance import ComplianceResult
from apps.review.intake.submissions import SubmissionStore, create_submission, ensure_compliance
from apps.review.programs import Submission
from apps.review.programs.store import ProgramStore
from protoneo.sdk import IngestOptions, KernelContext, vision_options

__all__ = ["SourceState", "SubmissionView", "submissions_router"]

_MAX_FILES = 8


class SourceState(BaseModel):
    source_id: str
    title: str
    mime: str
    status: str
    error: str | None = None


class SubmissionView(BaseModel):
    submission: Submission
    sources: list[SourceState]
    compliance: ComplianceResult | None
    """None while a source is still parsing or after a parse failed."""


async def _ingest(
    ctx: KernelContext, uploads: list[UploadFile], program_id: str, fast: bool
) -> list[str]:
    program = await ProgramStore(ctx).get(program_id)
    confidential = program.confidentiality == "confidential"
    vlm = None if fast else vision_options(ctx.lineup, ctx.llm, confidential=confidential)
    ids = []
    for i, upload in enumerate(uploads):
        suffix, title = client_name(upload.filename)
        folder = Path(tempfile.mkdtemp(prefix="protoneo-submission-"))
        try:
            path = folder / f"upload{i}{suffix}"
            await save_upload(upload, path, upload_limit())
            row = await ctx.sources.submit_file(
                path, IngestOptions(fast=fast, vlm=vlm), title=title or path.name,
                on_done=partial(shutil.rmtree, folder, ignore_errors=True),
            )  # fmt: skip
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        ids.append(row.source_id)
    return ids


async def submission_view(ctx: KernelContext, submission_id: str) -> SubmissionView:
    submission = await SubmissionStore(ctx).get(submission_id)
    rows = [await ctx.sources.get(sid) for sid in submission.source_ids]
    sources = [
        SourceState(source_id=r.source_id, title=r.title, mime=r.mime, status=r.status,
                    error=r.error)
        for r in rows
    ]  # fmt: skip
    compliance = None
    if all(r.status == "ready" for r in rows):
        compliance = await ensure_compliance(ctx, submission)
    return SubmissionView(submission=submission, sources=sources, compliance=compliance)


def submissions_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["review"])

    @router.post("/programs/{program_id}/submissions", status_code=201)
    async def create(program_id: str, request: Request) -> SubmissionView:
        """Upload the files of one submission; the main document (a PDF if any) leads."""
        async with request.form(max_files=_MAX_FILES, max_fields=8) as form:
            uploads = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
            if not uploads:
                raise HTTPException(422, "multipart field 'files' needs at least one file")
            title = str(form.get("title") or "") or None
            fast = str(form.get("fast", "")).lower() in ("1", "true", "on", "yes")
            source_ids = await _ingest(ctx, uploads, program_id, fast)
        submission = await create_submission(ctx, program_id, source_ids, title=title)
        await analysis_worker(ctx).ensure(submission.source_ids[0])
        return await submission_view(ctx, submission.submission_id)

    @router.get("/submissions/{submission_id}")
    async def get(submission_id: str) -> SubmissionView:
        return await submission_view(ctx, submission_id)

    @router.get("/submissions/{submission_id}/compliance")
    async def compliance(submission_id: str) -> ComplianceResult:
        return await ensure_compliance(ctx, await SubmissionStore(ctx).get(submission_id))

    return router
