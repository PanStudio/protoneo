"""A kernel server harness: a temp home and store, ScriptedLLM, and a v2 test app."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from pathlib import Path

import httpx
import pytest
from fastapi import APIRouter, FastAPI, WebSocket

from protoneo.api.factory import create_app
from protoneo.core.errors import NotFound
from protoneo.llm.testing import ScriptedLLM
from protoneo.policy.generic import GenericPolicy
from protoneo.runtime.context import KernelContext, build_context
from protoneo.runtime.manifest import AppManifest, UIPlugin

BASE = "http://127.0.0.1:5002"


def _probe_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter()

    @router.get("/ping")
    async def ping() -> dict[str, bool]:
        return {"ok": True}

    @router.get("/missing")
    async def missing() -> None:
        raise NotFound("nothing here")

    @router.websocket("/echo")
    async def echo(ws: WebSocket) -> None:
        await ws.accept()
        await ws.send_text("hello")
        await ws.close()

    return router


def probe_manifest(hooks: list[str]) -> AppManifest:
    async def started(ctx: KernelContext) -> None:
        hooks.append("startup")

    async def stopped(ctx: KernelContext) -> None:
        hooks.append("shutdown")

    return AppManifest(
        name="probe", display_name="Probe", version="0.1.0", description="Test app",
        policies={"probe_generic": lambda ctx: GenericPolicy()},
        router=_probe_router, ui=UIPlugin(route_prefix="/probe", nav_label="Probe", icon="flask"),
        on_startup=started, on_shutdown=stopped,
    )  # fmt: skip


@pytest.fixture
async def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[KernelContext]:
    for var in ("PROTONEO_LINEUP", "PROTONEO_CORS_ORIGINS", "PROTONEO_DB"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    context = await build_context(tmp_path, ScriptedLLM(), policies={"generic": GenericPolicy()})
    try:
        yield context
    finally:
        await context.close()


@pytest.fixture
def make_probe() -> Callable[[list[str]], AppManifest]:
    return probe_manifest


@pytest.fixture
def hooks() -> list[str]:
    return []


@pytest.fixture
async def app(ctx: KernelContext, hooks: list[str]) -> AsyncIterator[FastAPI]:
    application = create_app(ctx, [probe_manifest(hooks)], legacy=False, cors_origins=[])
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=BASE) as c:
        yield c
