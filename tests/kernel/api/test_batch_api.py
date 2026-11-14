"""§16: ``GET /api/v1/batch`` answers each read as it would alone, as soon as it is ready."""

from __future__ import annotations

import asyncio
import json
import zlib
from collections.abc import AsyncIterator

import httpx
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, StreamingResponse
from starlette.types import Message

from protoneo.api.caching import HttpCacheMiddleware
from protoneo.api.problems import install_problem_handlers
from protoneo.api.v1.batch import batch_router


def frames(body: bytes) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    while body:
        line, _, body = body.partition(b"\n")
        head = json.loads(line)
        head["body"], body = body[: head["length"]], body[head["length"] :]
        out.append(head)
    return out


async def test_each_part_matches_its_own_read(api: httpx.AsyncClient) -> None:
    paths = [
        "/api/v1/apps/probe/ping", "/api/v1/apps/probe/missing",
        "/api/v1/health", "/api/v1/runs?limit=2", "/api/v1/apps",
    ]  # fmt: skip
    res = await api.get(
        "/api/v1/batch", params={"path": paths}, headers={"Accept-Encoding": "gzip"}
    )

    assert res.status_code == 200
    assert res.headers["content-type"] == "application/x-protoneo-batch"
    assert "etag" not in res.headers and res.headers["content-encoding"] == "gzip"
    parts = sorted(frames(res.content), key=lambda f: int(str(f["i"])))
    assert [p["i"] for p in parts] == list(range(len(paths)))
    for path, part in zip(paths, parts, strict=True):
        alone = await api.get(path)
        assert (part["status"], part["type"]) == (alone.status_code, alone.headers["content-type"])
        assert json.loads(part["body"]) == alone.json(), path  # type: ignore[arg-type]
    assert parts[1]["status"] == 404


async def test_a_batch_takes_only_reads_under_the_api(api: httpx.AsyncClient) -> None:
    for bad in (["/assets/x.js"], ["/api/v1/batch?path=/api/v1/health"], ["/api/v1/%2e%2e/x"], []):
        res = await api.get("/api/v1/batch", params={"path": bad})
        assert res.status_code == 422, bad
    too_many = ["/api/v1/health"] * 33
    assert (await api.get("/api/v1/batch", params={"path": too_many})).status_code == 422


def streaming_app(release: asyncio.Event) -> FastAPI:
    app = FastAPI()
    install_problem_handlers(app)
    app.include_router(batch_router(), prefix="/api/v1")

    @app.get("/api/v1/slow")
    async def slow() -> PlainTextResponse:
        await release.wait()
        return PlainTextResponse("slow")

    @app.get("/api/v1/fast")
    async def fast() -> PlainTextResponse:
        return PlainTextResponse("fast")

    @app.get("/api/v1/stream")
    async def stream() -> StreamingResponse:
        async def forever() -> AsyncIterator[str]:
            while True:
                yield "data: tick\n\n"
                await asyncio.sleep(0.01)

        return StreamingResponse(forever(), media_type="text/event-stream")

    @app.get("/api/v1/broken")
    async def broken() -> StreamingResponse:
        async def cut() -> AsyncIterator[str]:
            yield "half of it"
            raise RuntimeError("the disk went away")

        # Not a 200, so the cache layer streams it on instead of buffering it.
        return StreamingResponse(cut(), status_code=203, media_type="text/plain")

    @app.get("/api/v1/short")
    async def short() -> PlainTextResponse:
        return PlainTextResponse("ab", headers={"content-length": "8"}, status_code=203)

    app.add_middleware(HttpCacheMiddleware)
    return app


async def test_a_ready_part_is_sent_before_a_slow_one_and_a_stream_is_refused() -> None:
    release = asyncio.Event()
    app = streaming_app(release)
    query = "&".join(f"path=/api/v1/{p}" for p in ("slow", "stream", "fast", "broken", "short"))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
        "scheme": "http", "server": ("t", 80), "client": ("c", 1), "root_path": "",
        "path": "/api/v1/batch", "raw_path": b"/api/v1/batch", "query_string": query.encode(),
        "headers": [(b"host", b"t"), (b"accept-encoding", b"gzip")],
    }  # fmt: skip
    sent: asyncio.Queue[Message] = asyncio.Queue()

    async def receive() -> Message:
        await asyncio.Event().wait()
        return {"type": "http.disconnect"}

    served = asyncio.create_task(app(scope, receive, sent.put))
    start = await asyncio.wait_for(sent.get(), 5)
    assert start["status"] == 200 and (b"content-encoding", b"gzip") in start["headers"]
    unpack = zlib.decompressobj(16 + zlib.MAX_WBITS)
    early = b""
    for _ in range(4):  # each flushed as it lands: all but the slow one
        early += unpack.decompress((await asyncio.wait_for(sent.get(), 5)).get("body", b""))
    got = {f["i"]: f for f in frames(early)}
    assert got[2]["body"] == b"fast" and got[1]["status"] == 422 and 0 not in got
    # A reply cut short is a failure, not a short 200.
    for cut in (got[3], got[4]):
        assert cut["status"] == 500 and b"no whole reply" in bytes(cut["body"])  # type: ignore[arg-type]
    release.set()
    rest = early
    while True:
        message = await asyncio.wait_for(sent.get(), 5)
        rest += unpack.decompress(message.get("body", b""))
        if not message.get("more_body"):
            break
    await served
    assert unpack.eof and {f["i"]: f["body"] for f in frames(rest)}[0] == b"slow"
