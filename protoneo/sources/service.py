"""SourceService: ingest files and text into immutable spans, and read them back.

A source is identified by ``(workspace, content_hash, parse_options_hash)``.
Ingesting content that already has a live source returns that source without
parsing again. A failed source is parsed again under the same ``source_id``.

Status moves ``pending`` (row and original artifact stored) to ``parsing`` to
``ready`` or ``failed``. Spans, crops, the Markdown artifact, meta and the final
title commit in one transaction, so a ready source is always complete. Parsing
runs off the event loop in a one-worker process pool that the service owns, or
in a thread through an injected ``parse_fn``. Figure description runs here in the
main process, after the parse and before the commit (D-29); ``meta.progress``
reports how far a source in ``parsing`` has come. ``on_event`` receives ``source_ready``
and ``source_failed``; the runtime event service replaces it in S1.13.
``submit_file`` and ``submit_text`` return at ``parsing`` and parse in a task
the service owns; ``close`` cancels those and marks their sources failed.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import logging
import multiprocessing
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, cast

from protoneo.core.aids import SourceAids
from protoneo.core.aitext import AiTextReport
from protoneo.core.canonical import sha256_hex
from protoneo.core.clock import now_iso
from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.ids import encode_ulid
from protoneo.core.spec import OutlineEntry, SourceKind, SourceSummary, Span
from protoneo.core.structure import SourceProgress
from protoneo.sources.aids.service import SourceAidsService
from protoneo.sources.aitext.service import AiTextService
from protoneo.sources.parsers import (
    DOCLING_FORMATS,
    IngestOptions,
    ParseOutput,
    ParseRequest,
    detect_format,
    mime_for,
    parse,
    parser_identity,
)
from protoneo.sources.search import SearchHit, search_spans
from protoneo.sources.segment import (
    Segment,
    assemble,
    bbox_coverage,
    crops_by_span,
    heading_title,
    row_to_span,
    span_to_row,
)
from protoneo.sources.vision import Describer, describe_crops
from protoneo.store import SourceRow, Store

__all__ = ["EmptySource", "EventCallback", "IngestOptions", "ParseFn", "SourceService"]

_log = logging.getLogger(__name__)
EventCallback = Callable[[str, dict[str, Any]], Awaitable[None] | None]
ParseFn = Callable[[ParseRequest], ParseOutput]


class EmptySource(ValidationFailed):
    type_uri = "urn:protoneo:error:empty-source"
    title = "Source has no extractable text"


class SourceService:
    def __init__(
        self,
        store: Store,
        *,
        parse_fn: ParseFn | None = None,
        describe: Describer | None = None,
        on_event: EventCallback | None = None,
        workspace_id: str = "ws_local",
    ) -> None:
        self._store = store
        self._aids = SourceAidsService(store)
        self._ai_text = AiTextService(store)
        self._parse_fn = parse_fn
        self._describe = describe
        self._on_event = on_event
        self._workspace_id = workspace_id
        self._pool: ProcessPoolExecutor | None = None
        self._locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._tasks: dict[str, asyncio.Task[SourceRow]] = {}

    # Ingest

    async def ingest_file(self, path: Path, options: IngestOptions | None = None) -> SourceRow:
        """Ingest a file. Returns the source row, whose status is ``ready`` or ``failed``."""
        data, request = await self._file_request(Path(path), options)
        return await self._ingest(data, request, kind="document", fallback_title=Path(path).name)

    async def submit_file(
        self,
        path: Path,
        options: IngestOptions | None = None,
        *,
        title: str | None = None,
        on_done: Callable[[], None] | None = None,
    ) -> SourceRow:
        """Store the source now and parse it in a task the service owns.

        Returns the row in status ``parsing``, or the live source already holding
        this content. ``title`` is the fallback title (the file name by default).
        ``on_done`` runs once the file is no longer needed, for example to delete
        a temporary upload. The parse outcome arrives through ``on_event``.
        """
        data, request = await self._file_request(Path(path), options)
        fallback = title or Path(path).name
        return await self._ingest(
            data, request, kind="document", fallback_title=fallback, background=True,
            on_done=on_done,
        )  # fmt: skip

    async def _file_request(
        self, path: Path, options: IngestOptions | None
    ) -> tuple[bytes, ParseRequest]:
        if not path.is_file():
            raise NotFound(f"file not found: {path}")
        fmt = detect_format(path.name, path=path)
        data = await asyncio.to_thread(path.read_bytes)
        opts = options or IngestOptions()
        if fmt not in DOCLING_FORMATS:
            # Only Docling cuts crops, so vision settings must not split this source's identity.
            opts = opts.model_copy(update={"vlm": None})
        return data, ParseRequest(fmt=fmt, filename=path.name, options=opts, path=str(path))

    async def ingest_text(
        self,
        text: str,
        *,
        title: str,
        mime: str = "text/markdown",
        options: IngestOptions | None = None,
        kind: SourceKind = "text",
    ) -> SourceRow:
        """Ingest Markdown or plain text given in memory, as ``kind`` (``transcript`` for a
        human's answer)."""
        request = _text_request(text, title, mime, options)
        return await self._ingest(text.encode("utf-8"), request, kind=kind, fallback_title=title)

    async def submit_text(
        self,
        text: str,
        *,
        title: str,
        mime: str = "text/markdown",
        options: IngestOptions | None = None,
    ) -> SourceRow:
        """Like ``submit_file`` for Markdown or plain text given in memory."""
        request = _text_request(text, title, mime, options)
        return await self._ingest(
            text.encode("utf-8"), request, kind="text", fallback_title=title, background=True
        )

    async def _ingest(
        self,
        data: bytes,
        request: ParseRequest,
        *,
        kind: str,
        fallback_title: str,
        background: bool = False,
        on_done: Callable[[], None] | None = None,
    ) -> SourceRow:
        content_hash = sha256_hex(data)
        options_hash = request.options.parse_options_hash()
        lock = self._locks.setdefault((content_hash, options_hash), asyncio.Lock())
        async with lock:
            existing = await self._store.sources.get_by_hash(
                self._workspace_id, content_hash, options_hash
            )
            if existing is not None and existing.status != "failed":
                if on_done is not None:
                    on_done()
                return existing
            row = existing or await self._create(
                data, request, kind=kind, content_hash=content_hash, title=fallback_title
            )
            if not background:
                return await self._parse_and_commit(row, request, fallback_title)
            # Status ``parsing`` under the lock: a concurrent ingest of the same
            # content returns this source instead of parsing it twice.
            await self._mark_parsing(row.source_id)
            self._spawn(
                row.source_id, self._parse_and_commit(row, request, fallback_title), on_done
            )
            return await self.get(row.source_id)

    def _spawn(
        self,
        source_id: str,
        work: Coroutine[Any, Any, SourceRow],
        on_done: Callable[[], None] | None,
    ) -> None:
        task = asyncio.create_task(work, name=f"source:{source_id}")
        self._tasks[source_id] = task

        def finished(_: asyncio.Task[SourceRow]) -> None:
            self._tasks.pop(source_id, None)
            if on_done is not None:
                on_done()

        task.add_done_callback(finished)

    async def _create(
        self, data: bytes, request: ParseRequest, *, kind: str, content_hash: str, title: str
    ) -> SourceRow:
        parser, parser_version = parser_identity(request.fmt)
        mime = mime_for(request.fmt, request.filename)
        row = SourceRow(
            source_id=source_id_for(
                self._workspace_id, content_hash, request.options.parse_options_hash()
            ),
            workspace_id=self._workspace_id,
            kind=kind,
            title=request.options.title or title,
            mime=mime,
            content_hash=content_hash,
            parser=parser,
            parser_version=parser_version,
            parse_options_hash=request.options.parse_options_hash(),
            status="pending",
            created_at=now_iso(),
        )
        async with self._store.tx() as tx:
            row.original_artifact = await self._store.artifacts.put(tx, data, mime)
            await self._store.sources.insert(tx, row)
        return row

    async def _mark_parsing(self, source_id: str) -> None:
        async with self._store.tx() as tx:
            await self._store.sources.update_status(tx, source_id, "parsing")
            await self._write_progress(tx, source_id, "parsing", 0, 0)

    async def _write_progress(
        self, tx: Any, source_id: str, stage: str, done: int, total: int
    ) -> None:
        progress = SourceProgress(stage=cast(Any, stage), done=done, total=total)
        meta = {"progress": progress.model_dump()}
        await self._store.sources.update_meta(tx, source_id, meta)

    async def _describe_figures(
        self, source_id: str, request: ParseRequest, output: ParseOutput
    ) -> tuple[list[Segment], dict[str, Any] | None]:
        """The segments with crops described, and ``meta.vision``. Raises when every crop fails."""
        vlm = request.options.vlm
        if request.options.fast or not vlm:
            return output.segments, None

        async def progress(stage: str, done: int, total: int) -> None:
            async with self._store.tx() as tx:
                await self._write_progress(tx, source_id, stage, done, total)

        return await describe_crops(
            output.segments, vlm, self._describe, output.meta.get("page_sizes", {}), progress
        )

    async def _parse_and_commit(
        self, row: SourceRow, request: ParseRequest, fallback_title: str
    ) -> SourceRow:
        await self._mark_parsing(row.source_id)
        started = time.monotonic()
        try:
            output = await self._run_parser(request)
            if not any(seg.text.strip() for seg in output.segments if seg.kind != "figure"):
                raise EmptySource(f"no text was extracted from {request.filename}")
            seconds = round(time.monotonic() - started, 3)
            segments, vision = await self._describe_figures(row.source_id, request, output)
        except Exception as exc:  # noqa: BLE001  (any parser failure marks the source failed)
            return await self._fail(row.source_id, exc)
        spans, markdown = assemble(row.source_id, segments)
        title = request.options.title or _first_heading(spans) or fallback_title
        meta = _source_meta(spans, markdown, output, seconds)
        if vision is not None:
            meta |= {"vision": vision, "undescribed": vision["undescribed"]}
        crops = crops_by_span(spans, segments)
        async with self._store.tx() as tx:
            await self._store.spans.insert_many(tx, [span_to_row(s) for s in spans])
            if crops:
                meta["crops"] = {
                    span_id: await self._store.artifacts.put(tx, crop, "image/png")
                    for span_id, crop in crops.items()
                }
            md_id = await self._store.artifacts.put(tx, markdown.encode("utf-8"), "text/markdown")
            await self._store.sources.set_markdown_artifact(tx, row.source_id, md_id)
            await self._store.sources.update_meta(tx, row.source_id, meta)
            await self._store.sources.update_title(tx, row.source_id, title)
            await self._store.sources.update_status(tx, row.source_id, "ready")
        try:
            # Part of preparing the source, like its spans; a failure here never fails the parse.
            await self._ai_text.get(row.source_id)
        except Exception:  # noqa: BLE001
            _log.exception("AI-text estimate failed for %s", row.source_id)
        await self._emit(
            "source_ready",
            {
                "source_id": row.source_id,
                "span_count": len(spans),
                "bbox_coverage": meta["bbox_coverage"],
            },
        )
        return await self.get(row.source_id)

    async def _fail(self, source_id: str, exc: BaseException) -> SourceRow:
        error = f"{type(exc).__name__}: {exc}"
        async with self._store.tx() as tx:
            await self._store.sources.update_status(tx, source_id, "failed", error=error)
            await self._store.sources.update_meta(tx, source_id, {})
        await self._emit("source_failed", {"source_id": source_id, "error": error})
        return await self.get(source_id)

    async def _run_parser(self, request: ParseRequest) -> ParseOutput:
        if self._parse_fn is not None:
            return await asyncio.to_thread(self._parse_fn, request)
        loop = asyncio.get_running_loop()
        pool = self._worker_pool()
        try:
            return await loop.run_in_executor(pool, functools.partial(parse, request))
        except Exception:
            if getattr(pool, "_broken", False):
                await self._shutdown_pool()
            raise

    def _worker_pool(self) -> ProcessPoolExecutor:
        if self._pool is None:
            # spawn, not fork: the store runs reader threads and fork would copy their locks.
            context = multiprocessing.get_context("spawn")
            self._pool = ProcessPoolExecutor(max_workers=1, mp_context=context)
        return self._pool

    async def _shutdown_pool(self) -> None:
        pool, self._pool = self._pool, None
        if pool is not None:
            await asyncio.to_thread(pool.shutdown, wait=True, cancel_futures=True)

    async def _emit(self, event_type: str, data: dict[str, Any]) -> None:
        if self._on_event is None:
            return
        result = self._on_event(event_type, data)
        if inspect.isawaitable(result):
            await result

    # Read

    async def get(self, source_id: str) -> SourceRow:
        row = await self._store.sources.get(source_id)
        if row is None:
            raise NotFound(f"source {source_id} not found")
        return row

    async def spans(self, source_id: str) -> list[Span]:
        return [row_to_span(r) for r in await self._store.spans.list(source_id)]

    async def aids(self, source_id: str) -> SourceAids:
        return await self._aids.get(source_id)

    async def ai_text(self, source_id: str) -> AiTextReport:
        """How likely it is that a model wrote the prose: a hint for the reader."""
        return await self._ai_text.get(source_id)

    async def markdown(self, source_id: str) -> str:
        """The source's Markdown: its span texts joined by blank lines."""
        row = await self.get(source_id)
        if row.markdown_artifact is None:
            raise NotFound(f"source {source_id} has no Markdown (status {row.status})")
        return await self._store.artifacts.get_text(row.markdown_artifact)

    async def search(self, source_ids: Sequence[str], query: str, k: int = 10) -> list[SearchHit]:
        return await search_spans(self._store, source_ids, query, k)

    async def summary(self, source_id: str) -> SourceSummary:
        row = await self.get(source_id)
        spans = await self.spans(source_id)
        outline = [
            OutlineEntry(
                span_id=s.span_id,
                title=heading_title(s.text),
                depth=max(1, len(s.locator.section_path)),
            )
            for s in spans
            if s.kind == "heading"
        ]
        return SourceSummary(
            source_id=source_id,
            title=row.title,
            kind=cast(SourceKind, row.kind),
            outline=outline,
            span_count=len(spans),
            char_count=sum(len(s.text) for s in spans),
        )

    async def close(self) -> None:
        """Stop background parses (their sources become ``failed``) and the parser pool."""
        tasks = dict(self._tasks)
        for task in tasks.values():
            task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
        for source_id in tasks:
            row = await self._store.sources.get(source_id)
            if row is not None and row.status in ("pending", "parsing"):
                await self._fail(source_id, _Interrupted("the server stopped during parsing"))
        await self._shutdown_pool()


def source_id_for(workspace_id: str, content_hash: str, options_hash: str) -> str:
    """The source ID, derived from the source identity instead of drawn at random.

    Span IDs embed it and prompts quote span IDs, so a random ID would make the
    same document under the same seed produce different requests in every run,
    and a run could not replay from a cassette (rule 14). The ULID timestamp is
    zero; listings order sources by ``created_at``.
    """
    digest = sha256_hex(f"{workspace_id}\n{content_hash}\n{options_hash}")
    return "src_" + encode_ulid(0, int(digest[:20], 16))


class _Interrupted(Exception):
    """A background parse cancelled by ``close``. Ingesting again parses anew."""


def _text_request(text: str, title: str, mime: str, options: IngestOptions | None) -> ParseRequest:
    fmt = detect_format("", mime)
    if fmt not in ("markdown", "text"):
        raise ValidationFailed(f"ingest_text accepts Markdown or plain text, not {mime}")
    return ParseRequest(fmt=fmt, filename=title, options=options or IngestOptions(), text=text)


def _first_heading(spans: Sequence[Span]) -> str | None:
    for span in spans:
        if span.kind == "heading":
            return heading_title(span.text) or None
    return None


def _source_meta(
    spans: Sequence[Span], markdown: str, output: ParseOutput, seconds: float
) -> dict[str, Any]:
    pages = sorted({s.locator.page for s in spans if s.locator.page is not None})
    meta: dict[str, Any] = dict(output.meta)
    meta.update(
        {
            "bbox_coverage": bbox_coverage(spans),
            "page_coverage": round(sum(1 for s in spans if s.locator.page) / len(spans), 4),
            "page_range": [pages[0], pages[-1]] if pages else None,
            "span_count": len(spans),
            "char_count": len(markdown),
            "kinds": dict(sorted(Counter(s.kind for s in spans).items())),
            "parse_seconds": seconds,
        }
    )
    return meta
