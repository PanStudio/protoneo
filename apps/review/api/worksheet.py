"""Worksheet routes, mounted at ``/api/v1/apps/review``.

    GET  /jobs/{id}/worksheet                      the form with the human's and panel's parts
    PUT  /jobs/{id}/worksheet/fields/{field}       {value?, confirmed?}
    POST /jobs/{id}/worksheet/fields/{field}/revise  {note}: one section back to the writer (202)
    POST /jobs/{id}/worksheet/form                 {form_text, submission?}: the offline file
    POST /jobs/{id}/worksheet/export               the filled .txt; 422 naming missing fields
    PUT  /jobs/{id}/worksheet/rulings/{crux}       {side, note?, value?}: the reviewer's call
    GET  /jobs/{id}/worksheet/verify               what the reviewer must check themselves
    PUT  /jobs/{id}/worksheet/checks/{item}        {done}: one of those, checked or not
    POST /jobs/{id}/worksheet/approve              signs the review as it stands
    GET  /jobs/{id}/worksheet/document?format=     your answers as markdown (default) or pdf
"""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, Path, Response
from pydantic import BaseModel, Field

from apps.review.export.pdf import PDF_MIME, markdown_to_pdf
from apps.review.jobs import JobStore
from apps.review.report_worker import ReportWorker
from apps.review.worksheet import Worksheets, section_reviser
from apps.review.worksheet.model import CheckUpdate, FieldUpdate, RulingUpdate, WorksheetView
from apps.review.worksheet.signoff import VerifyItem
from protoneo.sdk import Conflict, KernelContext

__all__ = ["FormFileBody", "ReviseBody", "worksheet_router"]

_CRUX = r"^(criterion|claim):[A-Za-z0-9_.\-]{1,120}$"
_ITEM = r"^(quote|numbers|external|artifact|proof):[A-Za-z0-9_:.\-]{1,200}$"


class ReviseBody(BaseModel):
    note: str = Field(min_length=1, max_length=8_000)


class FormFileBody(BaseModel):
    form_text: str = Field(min_length=1, max_length=2_000_000)
    submission: str | None = None


def worksheet_router(ctx: KernelContext, worker: ReportWorker) -> APIRouter:
    router = APIRouter(tags=["review"])
    sheets = Worksheets(ctx, section_reviser(ctx))

    @router.get("/jobs/{job_id}/worksheet")
    async def worksheet(job_id: str) -> WorksheetView:
        return await sheets.view(job_id)

    @router.put("/jobs/{job_id}/worksheet/fields/{field_id}")
    async def set_field(job_id: str, field_id: str, body: FieldUpdate) -> WorksheetView:
        return await sheets.update(job_id, field_id, body)

    @router.post("/jobs/{job_id}/worksheet/fields/{field_id}/revise", status_code=202)
    async def revise(job_id: str, field_id: str, body: ReviseBody) -> WorksheetView:
        job = await JobStore(ctx).get(job_id)
        if worker.building_templates(job.run_id) is not None:
            raise Conflict("the report is still being written; send it back when it is done")
        return await sheets.revise(job_id, field_id, body.note)

    @router.post("/jobs/{job_id}/worksheet/form")
    async def set_form(job_id: str, body: FormFileBody) -> WorksheetView:
        return await sheets.set_form(job_id, body.form_text, body.submission)

    @router.post("/jobs/{job_id}/worksheet/export")
    async def export(job_id: str) -> Response:
        filename, text = await sheets.export(job_id)
        return Response(
            content=text, media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )  # fmt: skip

    @router.put("/jobs/{job_id}/worksheet/rulings/{crux_id}")
    async def rule(
        job_id: str, body: RulingUpdate, crux_id: str = Path(pattern=_CRUX)
    ) -> WorksheetView:
        return await sheets.rule(job_id, crux_id, body)

    @router.get("/jobs/{job_id}/worksheet/verify")
    async def verify(job_id: str) -> list[VerifyItem]:
        return await sheets.verify(job_id)

    @router.put("/jobs/{job_id}/worksheet/checks/{item_id}")
    async def check(
        job_id: str, body: CheckUpdate, item_id: str = Path(pattern=_ITEM)
    ) -> WorksheetView:
        return await sheets.check(job_id, item_id, body.done)

    @router.post("/jobs/{job_id}/worksheet/approve")
    async def approve(job_id: str) -> WorksheetView:
        return await sheets.approve(job_id)

    @router.get("/jobs/{job_id}/worksheet/document", response_class=Response)
    async def document(
        job_id: str, format: Literal["markdown", "pdf"] = "markdown"
    ) -> Response:
        """The reviewer's own answers, question by question. Panel drafts stay out."""
        stem, text = await sheets.document(job_id)
        if format == "pdf":
            data = await asyncio.to_thread(markdown_to_pdf, text)
            return _download(data, PDF_MIME, f"{stem}.pdf")
        return _download(text, "text/markdown; charset=utf-8", f"{stem}.md")

    return router


def _download(content: str | bytes, mime: str, filename: str) -> Response:
    return Response(
        content=content, media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )  # fmt: skip
