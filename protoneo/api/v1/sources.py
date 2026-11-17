"""Source routes: upload, list, spans, search, the original file and its renderings (§16, §17).

``POST /sources`` takes a multipart ``file`` or a JSON ``TextSource``. The
upload streams to a private temporary file and stops once it passes
``PROTONEO_MAX_UPLOAD_MB`` (default 100). The client file name never becomes a
path: only its suffix (for format detection) and its base name (as the
fallback title) are kept. Parsing runs in the background; the route answers
``202`` with the source in status ``parsing``, and clients poll the source.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.types import Message, Receive

from protoneo.api.v1.schemas import (
    AiTextRequest,
    LatexFile,
    Page,
    SearchHitOut,
    SourceId,
    SourceOut,
    TextSource,
)
from protoneo.core.aitext import AiTextReport
from protoneo.core.errors import NotFound
from protoneo.core.spec import Span
from protoneo.core.structure import SourceStructure
from protoneo.runtime.context import KernelContext
from protoneo.sources.aitext import analyze_text
from protoneo.sources.latex import latex_files
from protoneo.sources.parsers import DOCLING_FORMATS, IngestOptions, detect_format
from protoneo.sources.segment import row_to_span
from protoneo.sources.structure import build_structure
from protoneo.sources.vision import vision_options

__all__ = ["MAX_UPLOAD_ENV", "max_upload_bytes", "sources_router"]

MAX_UPLOAD_ENV = "PROTONEO_MAX_UPLOAD_MB"
_FORM_OVERHEAD = 64 * 1024  # multipart boundaries and small fields
_CHUNK = 1024 * 1024
_SUFFIX = re.compile(r"^\.[A-Za-z0-9]{1,10}$")
_TRUE = frozenset({"1", "true", "on", "yes"})

_UPLOAD_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {"type": "string", "format": "binary"},
                        "fast": {"type": "boolean", "description": "Skip figure description"},
                    },
                }
            },
            "application/json": {"schema": TextSource.model_json_schema()},
        },
    }
}


def max_upload_bytes() -> int:
    return int(os.environ.get(MAX_UPLOAD_ENV, "100")) * 1024 * 1024


def _too_large(limit: int) -> HTTPException:
    return HTTPException(413, f"upload exceeds {limit // (1024 * 1024)} MB ({MAX_UPLOAD_ENV})")


def _limited(receive: Receive, limit: int) -> Receive:
    """A receive channel that fails with 413 once the body passes ``limit`` bytes."""
    seen = 0

    async def wrapped() -> Message:
        nonlocal seen
        message = await receive()
        seen += len(message.get("body", b""))
        if seen > limit:
            raise _too_large(limit)
        return message

    return wrapped


def _check_declared(request: Request, limit: int) -> None:
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise _too_large(limit)


def _client_name(filename: str | None) -> tuple[str, str]:
    """The safe suffix and title of a client file name. Neither is used as a path."""
    base = re.split(r"[\\/]", filename or "")[-1]
    base = "".join(ch for ch in base if ch.isprintable()).strip()[:200]
    suffix = Path(base).suffix
    return (suffix.lower() if _SUFFIX.match(suffix) else ""), base


async def _save(upload: UploadFile, target: Path, limit: int) -> None:
    size = 0
    with target.open("wb") as out:
        while chunk := await upload.read(_CHUNK):
            size += len(chunk)
            if size > limit:
                raise _too_large(limit)
            out.write(chunk)


def _options(ctx: KernelContext, path: Path, fast: bool) -> IngestOptions:
    """Figure description applies to Docling formats unless ``fast`` is set."""
    vlm = None
    if not fast and detect_format(path.name, path=path) in DOCLING_FORMATS:
        vlm = vision_options(ctx.lineup, ctx.llm)
    return IngestOptions(fast=fast, vlm=vlm)


async def _upload(ctx: KernelContext, request: Request) -> SourceOut:
    limit = max_upload_bytes()
    _check_declared(request, limit + _FORM_OVERHEAD)
    guarded = Request(request.scope, _limited(request.receive, limit + _FORM_OVERHEAD))
    async with guarded.form(max_files=1, max_fields=8) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(422, "multipart field 'file' is required")
        suffix, title = _client_name(upload.filename)
        folder = Path(tempfile.mkdtemp(prefix="protoneo-upload-"))
        try:
            path = folder / f"upload{suffix}"
            await _save(upload, path, limit)
            options = _options(ctx, path, str(form.get("fast", "")).lower() in _TRUE)
            row = await ctx.sources.submit_file(
                path, options, title=title or path.name,
                on_done=lambda: shutil.rmtree(folder, ignore_errors=True),
            )  # fmt: skip
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
    return SourceOut.of(row)


async def _text(ctx: KernelContext, request: Request) -> SourceOut:
    _check_declared(request, max_upload_bytes())
    try:
        body = TextSource.model_validate_json(await request.body())
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    row = await ctx.sources.submit_text(body.text, title=body.title, mime=body.mime)
    return SourceOut.of(row)


def sources_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["sources"])

    @router.post("/sources", status_code=202, openapi_extra=_UPLOAD_BODY)
    async def create_source(request: Request) -> SourceOut:
        """Upload a file (multipart ``file``) or send text (JSON). Parsing runs afterwards."""
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind == "multipart/form-data":
            return await _upload(ctx, request)
        if kind == "application/json":
            return await _text(ctx, request)
        raise HTTPException(415, "send multipart/form-data with a file, or application/json")

    @router.get("/sources")
    async def list_sources() -> Page[SourceOut]:
        return Page(items=[SourceOut.of(r) for r in await ctx.store.sources.list()])

    @router.get("/sources/{id}")
    async def get_source(source_id: SourceId) -> SourceOut:
        return SourceOut.of(await ctx.sources.get(source_id))

    @router.get("/sources/{id}/spans")
    async def list_spans(
        source_id: SourceId,
        from_seq: Annotated[int | None, Query(alias="from")] = None,
        to_seq: Annotated[int | None, Query(alias="to")] = None,
    ) -> Page[Span]:
        await ctx.sources.get(source_id)
        rows = await ctx.store.spans.list(source_id, from_seq=from_seq, to_seq=to_seq)
        return Page(items=[row_to_span(r) for r in rows])

    @router.get("/sources/{id}/search")
    async def search(
        source_id: SourceId,
        q: Annotated[str, Query(min_length=1)],
        k: Annotated[int, Query(ge=1, le=100)] = 10,
    ) -> Page[SearchHitOut]:
        await ctx.sources.get(source_id)
        hits = await ctx.sources.search([source_id], q, k)
        return Page(items=[SearchHitOut(**vars(h)) for h in hits])

    @router.get("/sources/{id}/file", response_class=Response)
    async def original_file(source_id: SourceId) -> Response:
        """The original bytes with the stored MIME type, for the document viewer."""
        row = await ctx.sources.get(source_id)
        if row.original_artifact is None:
            raise NotFound(f"source {source_id} has no stored original")
        data = await ctx.store.artifacts.get(row.original_artifact)
        name = re.sub(r"[^A-Za-z0-9._-]", "_", row.title)[:100] or row.source_id
        headers = {
            "Content-Disposition": f'inline; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
            # An uploaded HTML file must not run as a page of this origin.
            "Content-Security-Policy": "sandbox",
        }
        return Response(data, media_type=row.mime, headers=headers)

    @router.get("/sources/{id}/markdown", response_class=PlainTextResponse)
    async def markdown(source_id: SourceId) -> PlainTextResponse:
        """The rendered Markdown of a ready source."""
        text = await ctx.sources.markdown(source_id)
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    @router.get("/sources/{id}/files")
    async def tex_files(source_id: SourceId) -> Page[LatexFile]:
        """The files of a LaTeX source in inclusion order, for the viewer's file tabs."""
        row = await ctx.sources.get(source_id)
        if row.parser != "latex":
            raise NotFound(f"source {source_id} is not a LaTeX source")
        files = await latex_files(ctx.store, row)
        return Page(items=[LatexFile(path=p, text=t) for p, t in files.items()])

    @router.get("/sources/{id}/structure")
    async def structure(source_id: SourceId) -> SourceStructure:
        """The source's outline, objects and references, derived from its spans."""
        row = await ctx.sources.get(source_id)
        spans = await ctx.sources.spans(source_id)
        return build_structure(source_id, spans, row.meta.get("crops", {}))

    @router.get("/sources/{id}/ai-text")
    async def ai_text(source_id: SourceId) -> AiTextReport:
        """The style-pattern signal of the prose and, apart from it, what the writers
        declare about AI use. The signal is not a calibrated probability of AI authorship.
        Computed when the source is parsed; a hint for the reader that no assessment reads."""
        return await ctx.sources.ai_text(source_id)

    @router.post("/ai-text")
    async def ai_text_of(body: AiTextRequest) -> AiTextReport:
        """The same hint for pasted text, which is not stored."""
        return await asyncio.to_thread(analyze_text, body.text)

    @router.get(
        "/sources/{id}/figures/{span_id}/image",
        response_class=Response,
        responses={200: {"content": {"image/png": {}}}},
    )
    async def object_image(source_id: SourceId, span_id: str) -> Response:
        """The stored crop of a figure, table or equation span."""
        row = await ctx.sources.get(source_id)
        artifact = row.meta.get("crops", {}).get(span_id)
        if artifact is None:
            raise NotFound(f"span {span_id} has no stored crop")
        data = await ctx.store.artifacts.get(artifact)
        return Response(data, media_type="image/png", headers={"X-Content-Type-Options": "nosniff"})

    return router
