"""HTTP caching, conditional ETag evaluation, and streaming-safe gzip compression.

A hashed UI asset never changes under its name, so the middleware keeps each
asset's finished reply and answers it again from memory. A page load asks for
dozens of them, and each one otherwise walks every API route, reads its file
through several worker-thread hops, and is hashed and compressed again.
"""

from __future__ import annotations

import gzip
import hashlib
import re
from dataclasses import dataclass

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

__all__ = ["BATCH_MEDIA", "HttpCacheMiddleware", "accepts_gzip"]

# A batch of reads streams each reply as it is ready, so like an event stream
# it passes through unbuffered; it compresses itself (protoneo.api.v1.batch).
BATCH_MEDIA = "application/x-protoneo-batch"
_STREAMED = ("text/event-stream", BATCH_MEDIA)

_HASHED_ASSET_RE = re.compile(r"^/assets/.+-[A-Za-z0-9_-]{6,}\.[A-Za-z0-9]+$")
_IMMUTABLE_SOURCE_RE = re.compile(
    r"^/api/v1/sources/[^/]+/(?:file|figures/[^/]+/image)$"
)
_READY_SOURCE_DATA_RE = re.compile(r"^/api/v1/sources/[^/]+/(?:spans|structure)$")
_COMPRESSIBLE = (
    "application/json",
    "application/problem+json",
    "application/javascript",
    "text/javascript",
    "text/css",
    "text/html",
    "text/plain",
    "text/markdown",
    "image/svg+xml",
)
_MIN_GZIP_BYTES = 512
_MAX_BUFFER_BYTES = 24 * 1024 * 1024
_ASSET_REPLIES = 512


def _header_get(raw: list[tuple[bytes, bytes]], name: bytes) -> str:
    low = name.lower()
    for k, v in raw:
        if k.lower() == low:
            return v.decode("latin1")
    return ""


def _header_set(
    raw: list[tuple[bytes, bytes]], name: bytes, value: str
) -> list[tuple[bytes, bytes]]:
    low = name.lower()
    kept = [(k, v) for k, v in raw if k.lower() != low]
    kept.append((low, value.encode("latin1")))
    return kept


def _add_vary(raw: list[tuple[bytes, bytes]], token: str) -> list[tuple[bytes, bytes]]:
    cur = _header_get(raw, b"vary")
    parts = [p.strip() for p in cur.split(",") if p.strip()]
    if not any(p.lower() == token.lower() for p in parts):
        parts.append(token)
    return _header_set(raw, b"vary", ", ".join(parts))


def _etag_matches(if_none_match: str, etag: str) -> bool:
    if not if_none_match:
        return False
    norm = etag.removeprefix("W/").strip()
    for item in if_none_match.split(","):
        cand = item.strip()
        if cand == "*" or cand.removeprefix("W/").strip() == norm:
            return True
    return False


def _is_compressible(content_type: str) -> bool:
    media = content_type.split(";", 1)[0].strip().lower()
    if media == "text/event-stream":
        return False
    return media.startswith("text/") or media in _COMPRESSIBLE


def accepts_gzip(headers: Headers) -> bool:
    enc = headers.get("accept-encoding", "")
    for part in enc.split(","):
        name, _, params = part.strip().partition(";")
        if name.strip().lower() == "gzip":
            if "q=0" in params.replace(" ", ""):
                return False
            return True
    return False


@dataclass(frozen=True)
class _Reply:
    """A finished 200 reply, and the headers of a 304 for the same ETag."""

    start: Message
    body: bytes
    etag: str
    not_modified: list[tuple[bytes, bytes]]


class HttpCacheMiddleware:
    """Adds immutable asset headers, strong ETags with 304 replies, and gzip compression."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._assets: dict[tuple[str, bool], _Reply] = {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") not in ("GET", "HEAD"):
            await self.app(scope, receive, send)
            return
        req_headers = Headers(scope=scope)
        path: str = scope.get("path", "")
        method: str = scope["method"]
        if _keepable(path, req_headers, method):
            kept = self._assets.get((path, accepts_gzip(req_headers)))
            if kept is not None:
                await _send_reply(send, kept, req_headers, method)
                return
        await self._handle_get(scope, receive, send, req_headers, path, method)

    def _keep(self, path: str, req_headers: Headers, method: str, reply: _Reply) -> None:
        # A reply that went out as a 304 was never compressed, so it is not kept.
        if not _keepable(path, req_headers, method) or _etag_matches(
            req_headers.get("if-none-match", ""), reply.etag
        ):
            return
        if len(self._assets) >= _ASSET_REPLIES:
            self._assets.clear()
        self._assets[(path, accepts_gzip(req_headers))] = reply

    async def _handle_get(
        self, scope: Scope, receive: Receive, send: Send,
        req_headers: Headers, path: str, method: str,
    ) -> None:
        start_msg: Message | None = None
        chunks: list[bytes] = []
        buffered = 0
        passthrough = False

        async def wrapped_send(message: Message) -> None:
            nonlocal start_msg, buffered, passthrough
            if passthrough:
                await send(message)
                return
            if message["type"] == "http.response.start":
                raw_hdrs = list(message.get("headers", []))
                ctype = _header_get(raw_hdrs, b"content-type").lower()
                if message["status"] != 200 or ctype.startswith(_STREAMED):
                    passthrough = True
                    await send(message)
                    return
                start_msg = {**message, "headers": raw_hdrs}
                return
            if message["type"] == "http.response.body":
                assert start_msg is not None
                chunk = message.get("body", b"")
                more = bool(message.get("more_body", False))
                if buffered + len(chunk) > _MAX_BUFFER_BYTES:
                    passthrough = True
                    await send(start_msg)
                    for prev in chunks:
                        await send({"type": "http.response.body", "body": prev, "more_body": True})
                    chunks.clear()
                    await send(message)
                    return
                chunks.append(chunk)
                buffered += len(chunk)
                if more:
                    return
                reply = _finish(start_msg, b"".join(chunks), req_headers, path, method)
                await _send_reply(send, reply, req_headers, method)
                self._keep(path, req_headers, method, reply)

        await self.app(scope, receive, wrapped_send)


def _keepable(path: str, req_headers: Headers, method: str) -> bool:
    return method == "GET" and "range" not in req_headers and bool(_HASHED_ASSET_RE.match(path))


def _finish(
    start_msg: Message, body: bytes, req_headers: Headers, path: str, method: str
) -> _Reply:
    """The reply for a buffered 200: cache headers, an ETag, and gzip when it helps."""
    hdrs: list[tuple[bytes, bytes]] = list(start_msg["headers"])
    if _HASHED_ASSET_RE.match(path):
        hdrs = _header_set(hdrs, b"cache-control", "public, max-age=31536000, immutable")
    elif _IMMUTABLE_SOURCE_RE.match(path):
        hdrs = _header_set(hdrs, b"cache-control", "private, max-age=86400")
    elif _READY_SOURCE_DATA_RE.match(path) and b'"span_id"' in body:
        hdrs = _header_set(hdrs, b"cache-control", "private, max-age=300")
    elif path.startswith("/api/") and not _header_get(hdrs, b"cache-control"):
        hdrs = _header_set(hdrs, b"cache-control", "private, no-cache")

    etag = _header_get(hdrs, b"etag")
    if not etag:
        digest = hashlib.blake2b(body, digest_size=16).hexdigest()
        etag = f'"{digest}"'
        hdrs = _header_set(hdrs, b"etag", etag)

    ctype = _header_get(hdrs, b"content-type")
    already_encoded = bool(_header_get(hdrs, b"content-encoding"))
    can_gzip = _is_compressible(ctype) and not already_encoded
    if can_gzip:
        hdrs = _add_vary(hdrs, "Accept-Encoding")
    not_modified = [
        (k, v)
        for k, v in hdrs
        if k.lower() not in (b"content-length", b"content-type", b"content-encoding")
    ]
    if _etag_matches(req_headers.get("if-none-match", ""), etag):
        # A 304 sends no body, so this reply is not compressed or kept.
        return _Reply({**start_msg, "headers": hdrs}, body, etag, not_modified)

    out_body = body
    if method == "GET" and can_gzip and len(body) >= _MIN_GZIP_BYTES and accepts_gzip(req_headers):
        compressed = gzip.compress(body, compresslevel=1)
        if len(compressed) < len(body):
            out_body = compressed
            hdrs = _header_set(hdrs, b"content-encoding", "gzip")
    hdrs = _header_set(hdrs, b"content-length", str(len(out_body)))
    return _Reply({**start_msg, "headers": hdrs}, out_body, etag, not_modified)


async def _send_reply(send: Send, reply: _Reply, req_headers: Headers, method: str) -> None:
    if _etag_matches(req_headers.get("if-none-match", ""), reply.etag):
        await send({"type": "http.response.start", "status": 304, "headers": reply.not_modified})
        await send({"type": "http.response.body", "body": b"", "more_body": False})
        return
    await send(reply.start)
    await send(
        {
            "type": "http.response.body",
            "body": b"" if method == "HEAD" else reply.body,
            "more_body": False,
        }
    )
