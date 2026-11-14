"""§17: every /api/v1 route needs the token; the ?token= exchange sets the session cookie."""

from __future__ import annotations

import stat

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from protoneo.api.auth import COOKIE_NAME
from protoneo.runtime.context import KernelContext


def _v1_get_paths(app: FastAPI) -> list[str]:
    paths = [
        route.path
        for route in app.routes
        if isinstance(route, APIRoute)
        and route.path.startswith("/api/v1")
        and "GET" in route.methods
        and "{" not in route.path
    ]
    assert "/api/v1/health" in paths and "/api/v1/apps/probe/ping" in paths
    return paths


async def test_every_v1_route_rejects_a_missing_or_wrong_token(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    for path in [*_v1_get_paths(app), "/api/v1/openapi.json", "/api/v1/nowhere"]:
        bare = await client.get(path)
        assert bare.status_code == 401, path
        assert bare.headers["content-type"] == "application/problem+json"
        wrong = await client.get(path, headers={"Authorization": "Bearer " + "x" * 43})
        assert wrong.status_code == 401, path


async def test_every_v1_route_accepts_bearer_and_cookie(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    token = app.state.token
    for path in [*_v1_get_paths(app), "/api/v1/openapi.json"]:
        if path == "/api/v1/batch":
            path += "?path=/api/v1/health"  # a batch needs at least one part
        expected = 404 if path.endswith("/missing") else 200  # the probe's NotFound route
        client.cookies.clear()
        bearer = await client.get(path, headers={"Authorization": f"Bearer {token}"})
        assert bearer.status_code == expected, path
        # A bearer request without the session cookie receives it (the Vite dev server case).
        assert bearer.headers["set-cookie"].startswith(f"{COOKIE_NAME}={token};"), path
        client.cookies.clear()
        cookie = await client.get(path, headers={"Cookie": f"{COOKIE_NAME}={token}"})
        assert cookie.status_code == expected, path
        assert "set-cookie" not in cookie.headers, path


def test_token_file_is_private_and_stable(ctx: KernelContext, app: FastAPI) -> None:
    path = ctx.home / "token"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text().strip() == app.state.token
    assert len(app.state.token) >= 43  # 256 bits, url-safe base64


async def test_token_exchange_sets_cookie_and_strips_token(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    token = app.state.token
    response = await client.get(f"/runs/1?token={token}&tab=ledger")
    assert response.status_code == 303
    assert response.headers["location"] == "/runs/1?tab=ledger"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE_NAME}={token};")
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/" in cookie

    bad = await client.get("/?token=nope")
    assert bad.status_code == 401 and "set-cookie" not in bad.headers


def test_websocket_needs_the_token(app: FastAPI) -> None:
    token = app.state.token
    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/v1/apps/probe/echo") as ws:
            ws.receive_text()
    with client.websocket_connect(f"/api/v1/apps/probe/echo?token={token}") as ws:
        assert ws.receive_text() == "hello"
    client.cookies.set(COOKIE_NAME, token)
    with client.websocket_connect("/api/v1/apps/probe/echo") as ws:
        assert ws.receive_text() == "hello"
