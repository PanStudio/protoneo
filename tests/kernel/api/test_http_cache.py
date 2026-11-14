"""HTTP caching middleware invariants: ETag 304, immutable assets, gzip, and SSE passthrough."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, StreamingResponse
from fastapi.testclient import TestClient

from protoneo.api.auth import AuthMiddleware
from protoneo.api.caching import HttpCacheMiddleware


def _build_test_app() -> FastAPI:
    app = FastAPI()

    @app.get("/assets/index-a1b2c3d4.js")
    async def hashed_asset() -> PlainTextResponse:
        return PlainTextResponse("console.log('ok');\n" * 60, media_type="application/javascript")

    @app.get("/api/v1/sources/src_1/spans")
    async def spans() -> dict[str, object]:
        return {"items": [{"id": i, "text": "passage " * 20} for i in range(20)]}

    @app.get("/api/v1/stream")
    async def stream() -> StreamingResponse:
        async def gen() -> AsyncIterator[bytes]:
            yield b"data: one\n\n"
            yield b"data: two\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    app.add_middleware(HttpCacheMiddleware)
    app.add_middleware(AuthMiddleware, token="secret-token-0123456789abcdef012345")
    return app


def test_immutable_hashed_assets_and_gzip() -> None:
    client = TestClient(_build_test_app())
    res = client.get("/assets/index-a1b2c3d4.js", headers={"Accept-Encoding": "gzip"})
    assert res.status_code == 200
    assert res.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert res.headers.get("etag")
    assert "console.log" in res.text


def test_etag_304_and_auth_guard_precedes_cache() -> None:
    client = TestClient(_build_test_app())
    auth = {"Authorization": "Bearer secret-token-0123456789abcdef012345"}
    res = client.get("/api/v1/sources/src_1/spans", headers={**auth, "Accept-Encoding": "gzip"})
    assert res.status_code == 200
    etag = res.headers["etag"]
    assert etag.startswith('"')
    assert "Accept-Encoding" in res.headers.get("vary", "")

    cached = client.get("/api/v1/sources/src_1/spans", headers={**auth, "If-None-Match": etag})
    assert cached.status_code == 304
    assert cached.content == b""

    unauth = TestClient(_build_test_app()).get(
        "/api/v1/sources/src_1/spans", headers={"If-None-Match": etag}
    )
    assert unauth.status_code == 401


def test_sse_stream_is_never_buffered_or_compressed() -> None:
    client = TestClient(_build_test_app())
    auth = {"Authorization": "Bearer secret-token-0123456789abcdef012345"}
    res = client.get("/api/v1/stream", headers={**auth, "Accept-Encoding": "gzip"})
    assert res.status_code == 200
    assert "content-encoding" not in res.headers
    assert "etag" not in res.headers
    assert res.text == "data: one\n\ndata: two\n\n"


def test_hashed_asset_is_answered_again_from_memory() -> None:
    calls: list[str] = []
    app = FastAPI()

    @app.get("/assets/index-a1b2c3d4.js")
    async def hashed_asset() -> PlainTextResponse:
        calls.append("asset")
        return PlainTextResponse("console.log('ok');\n" * 60, media_type="application/javascript")

    app.add_middleware(HttpCacheMiddleware)
    client = TestClient(app)
    path = "/assets/index-a1b2c3d4.js"
    gz, plain = {"Accept-Encoding": "gzip"}, {"Accept-Encoding": "identity"}
    first = client.get(path, headers=gz)
    again = client.get(path, headers=gz)
    raw = [client.get(path, headers=plain) for _ in range(2)]
    unchanged = client.get(path, headers={**gz, "If-None-Match": first.headers["etag"]})

    # One read per encoding; the repeats and the 304 come from memory.
    assert calls == ["asset", "asset"]
    assert again.headers["content-encoding"] == "gzip" and again.text == first.text
    assert again.headers["etag"] == first.headers["etag"]
    assert all("content-encoding" not in r.headers and r.text == first.text for r in raw)
    assert unchanged.status_code == 304 and unchanged.content == b""
