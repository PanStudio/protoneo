"""Batch routes, mounted at ``/api/v1/apps/review``.

    POST /batches               multipart: ``program_id``, ``role``, ``label``, ``seed``,
                                ``concurrency`` (1 to 4), and ``files``
                                named by their path inside the folder the user picked
                                → the batch, already running (201)
    GET  /batches               batches, newest first
    GET  /batches/{id}          one batch with each item's progress
    POST /batches/{id}/resume   {concurrency?} → run the unfinished items again (202)

Uploaded files keep their folder structure under ``$PROTONEO_HOME/data/batches/``, and
the server groups them into submissions exactly as ``protoneo review batch`` groups a
directory: a folder of documents gives one submission per document, a folder of packet
folders one per packet, keyed by the folder name. Only documents are kept.
"""

from __future__ import annotations

import shutil
import uuid
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile

from apps.review.api.programs import casting_preview
from apps.review.api.uploads import relative_parts, save_upload, upload_limit
from apps.review.batch import (
    DOCUMENT_SUFFIXES,
    Batch,
    BatchItem,
    BatchStore,
    create_batch,
    discover_inputs,
)
from apps.review.batch_runner import MAX_CONCURRENCY, BatchRunner, sync_items
from apps.review.programs import JobRole
from apps.review.programs.store import ProgramStore
from protoneo.sdk import KernelContext, ValidationFailed

__all__ = ["BatchItemView", "BatchView", "ResumeRequest", "batches_router"]

_MAX_FILES = 2000
_ROLES: tuple[JobRole, ...] = ("author", "advisor", "reviewer", "organizer", "instructor")


class BatchItemView(BaseModel):
    item_key: str
    input_name: str
    job_id: str | None
    run_id: str | None
    status: str
    """pending, running, completed, failed or stopped."""
    error: str | None


class BatchView(BaseModel):
    batch_id: str
    program_id: str
    label: str
    role: JobRole
    seed: int
    created_at: str
    running: bool
    concurrency: int | None
    """How many items run at once while the batch runs; None when it is not running."""
    counts: dict[str, int]
    items: list[BatchItemView]


class ResumeRequest(BaseModel):
    concurrency: int = Field(1, ge=1, le=MAX_CONCURRENCY)


async def batch_view(ctx: KernelContext, runner: BatchRunner, batch: Batch) -> BatchView:
    items = await sync_items(ctx, await BatchStore(ctx).items(batch.batch_id))
    level = runner.running(batch.batch_id)
    return BatchView(
        batch_id=batch.batch_id, program_id=batch.program_id, label=batch.label,
        role=batch.role, seed=batch.seed,
        created_at=batch.created_at, running=level is not None, concurrency=level,
        counts=dict(Counter(i.status for i in items)), items=[_item(i) for i in items],
    )  # fmt: skip


def _item(i: BatchItem) -> BatchItemView:
    return BatchItemView(
        item_key=i.item_key, input_name=Path(i.input_path).name, job_id=i.job_id,
        run_id=i.run_id, status=i.status, error=i.error,
    )  # fmt: skip


async def _store_files(uploads: list[UploadFile], folder: Path) -> Path:
    """Save the documents under ``folder`` by their relative paths; return the root to
    group: the single top folder they share, else ``folder``."""
    tops: set[str] = set()
    saved = 0
    for upload in uploads:
        parts = relative_parts(upload.filename)
        if parts is None or Path(parts[-1]).suffix.lower() not in DOCUMENT_SUFFIXES:
            continue
        target = folder.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        await save_upload(upload, target, upload_limit())
        tops.add(parts[0] if len(parts) > 1 else "")
        saved += 1
    if not saved:
        suffixes = " ".join(sorted(DOCUMENT_SUFFIXES))
        raise ValidationFailed(f"no documents among the uploaded files; expected {suffixes}")
    return folder / tops.pop() if len(tops) == 1 and "" not in tops else folder


def _form_int(value: object, name: str, default: int, low: int, high: int) -> int:
    try:
        number = int(str(value)) if value not in (None, "") else default
    except ValueError as exc:
        problem = [f"{name}: not a number"]
        raise ValidationFailed(f"{name} must be a whole number", errors=problem) from exc
    if not low <= number <= high:
        raise ValidationFailed(f"{name} must be {low} to {high}", errors=[f"{name}: out of range"])
    return number


async def _create(ctx: KernelContext, runner: BatchRunner, request: Request) -> BatchView:
    folder = ctx.home / "data" / "batches" / f"upload_{uuid.uuid4().hex[:20]}"
    async with request.form(max_files=_MAX_FILES, max_fields=16) as form:
        program_id = str(form.get("program_id") or "")
        raw_role = str(form.get("role") or "author")
        if raw_role not in _ROLES:
            raise ValidationFailed(f"unknown role {raw_role!r}", errors=[f"role: one of {_ROLES}"])
        role: JobRole = raw_role
        program = await ProgramStore(ctx).get(program_id)
        casting_preview(ctx, program)
        seed = _form_int(form.get("seed"), "seed", 0, 0, 2**31 - 1)
        level = _form_int(form.get("concurrency"), "concurrency", 1, 1, MAX_CONCURRENCY)
        uploads = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
        if not uploads:
            raise HTTPException(422, "multipart field 'files' needs at least one file")
        folder.mkdir(parents=True)
        try:
            root = await _store_files(uploads, folder)
            batch = await create_batch(
                ctx, program_id, discover_inputs([root]), label=str(form.get("label") or ""),
                role=role, seed=seed,
            )  # fmt: skip
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
    runner.start(batch.batch_id, level)
    return await batch_view(ctx, runner, batch)


def batches_router(ctx: KernelContext, runner: BatchRunner) -> APIRouter:
    router = APIRouter(tags=["review"])

    @router.post("/batches", status_code=201)
    async def create(request: Request) -> BatchView:
        """Upload a folder of submissions and review them all under one program."""
        return await _create(ctx, runner, request)

    @router.get("/batches")
    async def list_batches(limit: int = Query(50, ge=1, le=500)) -> list[BatchView]:
        return [await batch_view(ctx, runner, b) for b in await BatchStore(ctx).recent(limit)]

    @router.get("/batches/{batch_id}")
    async def get(batch_id: str) -> BatchView:
        return await batch_view(ctx, runner, await BatchStore(ctx).get(batch_id))

    @router.post("/batches/{batch_id}/resume", status_code=202)
    async def resume(batch_id: str, body: ResumeRequest | None = None) -> BatchView:
        batch = await BatchStore(ctx).get(batch_id)
        runner.start(batch_id, body.concurrency if body is not None else 1)
        return await batch_view(ctx, runner, batch)

    return router
