"""``GET /api/v1/batch``: many reads in one request (architecture §16).

A page asks for several small reads in the same moment. The UI's API client
sends those together, ``?path=/api/v1/...`` once per read, so the page makes
one request where it made one per read.

Each part runs through the whole app as a GET of its own, with the batch's
credentials, so its token check, problem reply and cache headers are the ones
it gets alone. The parts run side by side and each reply streams back the
moment it is ready, so a slow part never holds a fast one back. A reply is one
JSON line, ``{"i", "status", "type", "length"}``, then exactly ``length`` body
bytes; ``i`` is the part's place in the request. When the client takes gzip,
the whole stream is compressed and flushed after each reply. Only reads under
``/api/v1`` are allowed, and an event stream is refused, since it never ends. A
part whose reply fails before its last byte answers 500, never a cut-short 200.
"""

from __future__ import annotations

import asyncio
import json
import logging
import zlib
from collections.abc import AsyncIterator
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Scope

from protoneo.api.caching import BATCH_MEDIA, accepts_gzip
from protoneo.api.problems import PROBLEM_JSON, REQUEST_INVALID, problem
from protoneo.core.errors import ValidationFailed

__all__ = ["BATCH_PARTS", "batch_router"]

log = logging.getLogger(__name__)

BATCH_PARTS = 32
_PREFIX = "/api/v1/"
_SELF = "/api/v1/batch"
# Each part answers as it would alone, uncompressed: the batch is what is compressed.
_DROPPED = {b"accept", b"accept-encoding", b"if-none-match", b"if-modified-since", b"range"}
_ACCEPT = (b"accept", b"application/json, application/problem+json")


def batch_router() -> APIRouter:
    router = APIRouter(tags=["system"])

    @router.get(
        "/batch",
        response_class=StreamingResponse,
        responses={200: {"content": {BATCH_MEDIA: {}}, "description": "One framed reply per part"}},
    )
    async def batch(
        request: Request, path: Annotated[list[str], Query(max_length=BATCH_PARTS)]
    ) -> StreamingResponse:
        """Several GET reads at once; each reply streams back as soon as it is ready."""
        bad = [p for p in path if not _readable(p)]
        if not path or bad:
            raise ValidationFailed(
                errors=[f"not a read under {_PREFIX}: {p}" for p in bad] or ["no path"]
            )
        headers = {"cache-control": "no-store", "vary": "Accept-Encoding"}
        replies = _replies(request.scope, path)
        if accepts_gzip(Headers(scope=request.scope)):
            headers["content-encoding"] = "gzip"
            replies = _gzipped(replies, len(path))
        return StreamingResponse(replies, media_type=BATCH_MEDIA, headers=headers)

    return router


def _readable(target: str) -> bool:
    path = unquote(target.partition("?")[0])
    return path.startswith(_PREFIX) and path != _SELF and ".." not in path.split("/")


async def _replies(scope: Scope, paths: list[str]) -> AsyncIterator[bytes]:
    app: ASGIApp = scope["app"]
    headers = [(k, v) for k, v in scope["headers"] if k.lower() not in _DROPPED] + [_ACCEPT]
    parts = [asyncio.create_task(_part(app, scope, headers, i, p)) for i, p in enumerate(paths)]
    try:
        for ready in asyncio.as_completed(parts):
            yield await ready
    finally:
        for part in parts:
            part.cancel()


async def _gzipped(frames: AsyncIterator[bytes], count: int) -> AsyncIterator[bytes]:
    # Level 1, as for single replies; a sync flush lets each reply be read as it lands.
    packer = zlib.compressobj(1, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
    async for frame in frames:
        count -= 1
        yield packer.compress(frame) + packer.flush(zlib.Z_SYNC_FLUSH if count else zlib.Z_FINISH)
    if count:
        yield packer.flush()


async def _part(
    app: ASGIApp, scope: Scope, headers: list[tuple[bytes, bytes]], i: int, target: str
) -> bytes:
    path, _, query = target.partition("?")
    sub: Scope = {
        "type": "http", "asgi": scope.get("asgi", {"version": "3.0"}),
        "http_version": scope.get("http_version", "1.1"), "method": "GET",
        "scheme": scope.get("scheme", "http"), "server": scope.get("server"),
        "client": scope.get("client"), "root_path": "", "path": unquote(path),
        "raw_path": path.encode(), "query_string": query.encode(), "headers": headers,
    }  # fmt: skip
    if "state" in scope:
        sub["state"] = dict(scope["state"])
    start: Message | None = None
    chunks: list[bytes] = []
    over = asyncio.Event()
    asked = whole = False

    async def receive() -> Message:
        nonlocal asked
        if not asked:
            asked = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await over.wait()
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        nonlocal start, whole
        if message["type"] == "http.response.start":
            start = message
            if _endless(message):
                over.set()
                raise _Endless(target)
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))
            whole = not message.get("more_body", False)

    try:
        await app(sub, receive, send)
    except Exception:
        if start is None or not _endless(start):
            log.exception("batch part %s failed", target)
    if start is not None and _endless(start):
        refused = problem(422, REQUEST_INVALID, f"an event stream cannot be batched: {target}")
        return _frame(i, 422, PROBLEM_JSON, bytes(refused.body))
    body = b"".join(chunks)
    stated = _header(start, b"content-length") if start is not None else ""
    if start is None or not whole or (stated.isdigit() and int(stated) != len(body)):
        failed = problem(500, "urn:protoneo:error:internal", f"no whole reply for {target}")
        return _frame(i, 500, PROBLEM_JSON, bytes(failed.body))
    return _frame(i, start["status"], _type_of(start), body)


class _Endless(Exception):
    """An event stream started inside a batch; it is cut off and refused."""


def _endless(start: Message) -> bool:
    return _type_of(start).startswith("text/event-stream")


def _type_of(start: Message) -> str:
    return _header(start, b"content-type")


def _header(start: Message, name: bytes) -> str:
    for key, value in start.get("headers", []):
        if key.lower() == name:
            return bytes(value).decode("latin-1")
    return ""


def _frame(i: int, status: int, media: str, body: bytes) -> bytes:
    head = {"i": i, "status": status, "type": media, "length": len(body)}
    return json.dumps(head, separators=(",", ":")).encode() + b"\n" + body
