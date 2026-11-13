"""A kernel server harness: a temp home and store, ScriptedLLM, and a v2 test app.

``kit`` hands tests the shared helpers: the scripted panel answer, a generic
run spec, a gate that holds chosen LLM requests, a poll helper, and an
in-process ASGI WebSocket client (no sockets, same event loop).
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import APIRouter, FastAPI, WebSocket
from starlette.types import ASGIApp, Message

from protoneo.api.factory import create_app
from protoneo.core.errors import NotFound
from protoneo.llm.gateway import TokenCallback
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest, LLMResult, ModelInfo
from protoneo.policy.generic import GenericPolicy
from protoneo.runtime.context import KernelContext, build_context
from protoneo.runtime.manifest import AppManifest, UIPlugin
from protoneo.sources.parsers import parse

BASE = "http://127.0.0.1:5002"
FIXTURES = Path(__file__).parents[2] / "fixtures" / "sources"
VALUES = {"p_a": 2, "p_b": 3, "p_c": 4}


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


# Scripted panel


def _event(kind: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "local_id": "c1", "kind": kind, "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    return base | kw


def write_sections(req: LLMRequest) -> list[str]:
    """The sections a write turn that writes several at once asks for, else ``[]``."""
    return re.findall(r'^Section "([^"]+)", titled', req.messages[-1].content, re.M)


def respond(req: LLMRequest) -> dict[str, Any]:
    """Assessors state a value on ``q1``, the synthesizer writes a note, writers sections."""
    kind, pid = req.tags.get("kind"), req.tags.get("participant_id", "")
    if kind == "write":
        section = {"body_md": "The panel split on feasibility.", "citations": []}
        ids = write_sections(req)
        return {"sections": dict.fromkeys(ids, section)} if ids else section
    if kind == "synthesize":
        return {"events": [_event("note", text="The panel is split on feasibility.")]}
    value = VALUES.get(pid, 3)
    stance = _event("stance", criterion_id="q1", value=value, confidence=0.7, text="ok")
    return {"events": [stance]}


def generic_spec(source_id: str | None = None, **budget: Any) -> dict[str, Any]:
    """A RunSpec for the kernel ``generic`` app: three assessors and a synthesizer."""
    panel = [
        {"participant_id": p, "kind": "ai", "role": "member", "model": "local/m",
         "capabilities": ["assess"]}
        for p in VALUES
    ]  # fmt: skip
    synth = {
        "participant_id": "p_syn", "kind": "ai", "role": "chair", "model": "local/s",
        "capabilities": ["synthesize"],
    }  # fmt: skip
    return {
        "app": "generic", "policy": "generic", "title": "API run",
        "sources": [source_id] if source_id else [],
        "criteria": [{
            "criterion_id": "q1", "title": "Feasibility",
            "scale": {"kind": "ordinal", "min": 1, "max": 4, "step": 1},
        }],
        "participants": [*panel, synth],
        "protocol": {"name": "sequence", "params": {"phases": [
            {"name": "independent"}, {"name": "synthesize"}]}},
        "budget": budget,
    }  # fmt: skip


class GatedLLM:
    """Holds requests matching ``block`` until ``gate`` is set, then answers from ``inner``."""

    def __init__(self, inner: ScriptedLLM, block: Callable[[LLMRequest], bool]) -> None:
        self.inner = inner
        self.block = block
        self.gate = asyncio.Event()
        self.waiting = 0

    def capabilities(self, model: str) -> ModelInfo:
        return self.inner.capabilities(model)

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        if self.block(req):
            self.waiting += 1
            await self.gate.wait()
        return await self.inner.generate(req, on_token=on_token)


async def until(predicate: Callable[[], Any], timeout: float = 10.0) -> None:
    async with asyncio.timeout(timeout):
        while not await _value(predicate()):
            await asyncio.sleep(0.01)


async def _value(result: Any) -> Any:
    return await result if asyncio.iscoroutine(result) else result


class WSClosed(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"websocket closed with {code}")
        self.code = code


class WSClient:
    """A WebSocket client that drives an ASGI app directly on the running loop."""

    def __init__(self, app: ASGIApp, path: str, query: str = "", token: str = "") -> None:
        self.scope: dict[str, Any] = {
            "type": "websocket", "asgi": {"version": "3.0"}, "scheme": "ws",
            "path": path, "raw_path": path.encode(), "query_string": query.encode(),
            "headers": [(b"authorization", f"Bearer {token}".encode())],
            "server": ("127.0.0.1", 5002), "client": ("127.0.0.1", 40000),
            "root_path": "", "subprotocols": [], "state": {},
        }  # fmt: skip
        self.app = app
        self.to_app: asyncio.Queue[Message] = asyncio.Queue()
        self.from_app: asyncio.Queue[Message] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> WSClient:
        self.task = asyncio.create_task(self.app(self.scope, self.to_app.get, self.from_app.put))
        await self.to_app.put({"type": "websocket.connect"})
        first = await asyncio.wait_for(self.from_app.get(), 5)
        if first["type"] != "websocket.accept":
            raise WSClosed(int(first.get("code", 1000)))
        return self

    async def receive(self, timeout: float = 5.0) -> dict[str, Any]:
        message = await asyncio.wait_for(self.from_app.get(), timeout)
        if message["type"] == "websocket.close":
            raise WSClosed(int(message.get("code", 1000)))
        data: dict[str, Any] = json.loads(message["text"])
        return data

    async def next_event(self, timeout: float = 5.0) -> dict[str, Any]:
        """The next durable event message, skipping token messages."""
        while (message := await self.receive(timeout))["type"] != "event":
            pass
        return message

    async def __aexit__(self, *exc: object) -> None:
        await self.to_app.put({"type": "websocket.disconnect", "code": 1000})
        if self.task is not None:
            await asyncio.wait_for(self.task, 5)


class Kit:
    respond = staticmethod(respond)
    write_sections = staticmethod(write_sections)
    generic_spec = staticmethod(generic_spec)
    until = staticmethod(until)
    Gated = GatedLLM
    WS = WSClient
    WSClosed = WSClosed
    FIXTURES = FIXTURES


@pytest.fixture
def kit() -> type[Kit]:
    return Kit


@pytest.fixture
def llm() -> ScriptedLLM:
    return ScriptedLLM(default=respond)


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("PROTONEO_LINEUP", "PROTONEO_CORS_ORIGINS", "PROTONEO_DB", "PROTONEO_APPS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
async def ctx(isolated_env: Path, llm: ScriptedLLM) -> AsyncIterator[KernelContext]:
    context = await build_context(
        isolated_env, llm, policies={"generic": GenericPolicy()}, parse_fn=parse
    )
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


@pytest.fixture
async def api(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """A client that sends the bearer token."""
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {app.state.token}"}
    async with httpx.AsyncClient(transport=transport, base_url=BASE, headers=headers) as c:
        yield c
