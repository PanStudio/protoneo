"""Venue form routes, mounted at ``/api/v1/apps/review``.

    POST /jobs/{id}/form/preview   the venue's offline file → its review blocks, the block
                                   this job fills, and every field with the reviewer's
                                   answer or, marked as such, the panel's draft
    POST /jobs/{id}/form           the same → the filled file; 422 naming each required
                                   field the reviewer has not answered

The offline file comes from the client every time, as with ``protoneo review form --form``:
it holds one block per assigned submission and the reviewer's own header, which the
program does not store. The answers are the job's worksheet, and the file carries only
the ones the reviewer owns (D-37): a panel draft is shown in the preview and never
written. The reviewer answers through the worksheet's field route.
"""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from apps.review.export.offline_forms import form_inputs, plan_answers, submission_key
from apps.review.jobs import JobStore
from apps.review.linklings import parse
from apps.review.worksheet import Worksheets, section_reviser
from protoneo.sdk import KernelContext, ValidationFailed

__all__ = ["FieldView", "FilledForm", "FormBlock", "FormPreview", "FormRequest", "forms_router"]

Answer = str | bool


class FormRequest(BaseModel):
    form_text: str = Field(min_length=1, max_length=2_000_000)
    """The venue's offline review file, as the reviewer downloaded it."""
    submission: str | None = None
    """The block to fill; the preview suggests one when omitted."""


class FormBlock(BaseModel):
    submission: str
    title: str | None


class FieldView(BaseModel):
    field_id: str
    question: str
    instructions: str
    kind: Literal["choice", "text", "confirm"]
    required: bool
    options: list[str]
    source: Literal["criterion", "section", "human"]
    ref: str | None
    value: Answer | None
    origin: Literal["ledger", "report", "human"] | None
    """Where ``value`` comes from; None while the field has no answer."""
    draft: bool = False
    """``value`` is the panel's draft: shown to read, never written into the file."""


class FormPreview(BaseModel):
    blocks: list[FormBlock]
    submission: str | None
    """The block this job fills: the request's, else the one the run records or whose
    title matches the job's, else None and the reviewer picks."""
    fields: list[FieldView]
    missing: list[str]
    """Field ids of required fields the reviewer has not answered; the fill refuses
    until empty, whatever the panel drafted for them."""


class FilledForm(BaseModel):
    submission: str
    filename: str
    text: str
    fields: list[FieldView]


def _norm(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _suggest(blocks: list[FormBlock], meta: dict[str, object], title: str) -> str | None:
    keys = {b.submission.lower(): b.submission for b in blocks}
    try:
        recorded = submission_key(meta).lower()
    except ValidationFailed:
        recorded = ""
    if recorded in keys:
        return keys[recorded]
    wanted = _norm(title)
    by_title = [b.submission for b in blocks if wanted and _norm(b.title) == wanted]
    if len(by_title) == 1:
        return by_title[0]
    return blocks[0].submission if len(blocks) == 1 else None


async def _preview(
    ctx: KernelContext, sheets: Worksheets, job_id: str, body: FormRequest
) -> FormPreview:
    store = JobStore(ctx)
    job = await store.get(job_id)
    inputs = await form_inputs(ctx, job.run_id)
    blocks = [FormBlock(submission=b.submission, title=b.title)
              for b in parse(body.form_text) if b.submission]  # fmt: skip
    if body.submission is not None and body.submission not in {b.submission for b in blocks}:
        known = ", ".join(b.submission for b in blocks)
        raise ValidationFailed(
            f"the file has no block for {body.submission!r}; it has {known}",
            errors=[f"submission: not in the file ({known})"],
        )
    title = (await store.submission(job.submission_id)).title
    key = body.submission or _suggest(blocks, inputs.meta, title)
    plans = plan_answers(
        inputs.form, decisions=inputs.decisions, sections=inputs.sections,
        human=await sheets.answers(job_id),
    )  # fmt: skip
    fields = [
        FieldView(
            field_id=p.field.field_id, question=p.field.question,
            instructions=p.field.instructions, kind=p.field.kind, required=p.field.required,
            options=list(p.field.options), source=p.field.source, ref=p.field.ref,
            value=p.answer.value if p.answer else None,
            origin=p.answer.origin if p.answer else None,
            draft=p.answer is not None and p.answer.origin != "human",
        )
        for p in plans
    ]  # fmt: skip
    missing = [f.field_id for f in fields if f.required and f.origin != "human"]
    return FormPreview(blocks=blocks, submission=key, fields=fields, missing=missing)


def forms_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["review"])
    sheets = Worksheets(ctx, section_reviser(ctx))

    @router.post("/jobs/{job_id}/form/preview")
    async def preview(job_id: str, body: FormRequest) -> FormPreview:
        return await _preview(ctx, sheets, job_id, body)

    @router.post("/jobs/{job_id}/form")
    async def fill(job_id: str, body: FormRequest) -> FilledForm:
        """The file the reviewer uploads: the worksheet's own answers only, as its export."""
        plan = await _preview(ctx, sheets, job_id, body)
        if plan.submission is None:
            raise ValidationFailed(
                "pick the block of the offline file this review fills",
                errors=["submission: required when the file has several blocks"],
            )
        filename, text = await sheets.export(job_id, body.form_text, plan.submission)
        return FilledForm(
            submission=plan.submission, filename=filename, text=text, fields=plan.fields
        )

    return router
