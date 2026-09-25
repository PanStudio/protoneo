"""``WS /api/v1/runs/{id}/events?after=<seq>``: the run's event stream (architecture §12.3).

The socket replays the durable events after ``after`` from the store, then
streams live durable events until the client closes it. It stays open after
the run's terminal event, because report builds and interviews append durable
events to a finished run. Token deltas of a turn that is still open when its
``turn_started`` arrives, or that is still open when the socket connects (its
recent tail first), are interleaved as they stream. Reconnecting with the
last ``seq`` received is lossless for durable events; tokens are ephemeral.

Messages:
- ``{"type": "event", "seq", "event_type", "data", "created_at"}`` (durable)
- ``{"type": "token", "turn_id", "text"}`` (ephemeral)

An unknown run closes the socket with code 4404. Authentication is the router's
``require_token`` (cookie, bearer header or ``?token=``).
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, Query, WebSocket

from protoneo.api.v1.schemas import RunId
from protoneo.core.events import TURN_STARTED
from protoneo.runtime.context import KernelContext
from protoneo.store import EventRow

__all__ = [
    "CLOSE_UNKNOWN_RUN",
    "EVENTS_PATH",
    "document_websockets",
    "event_message",
    "events_router",
]

CLOSE_UNKNOWN_RUN = 4404
_CLOSE_SERVER_ERROR = 1011
_OPEN_TURNS = frozenset({"pending", "running"})

Message = dict[str, Any]


def event_message(row: EventRow) -> Message:
    return {
        "type": "event", "seq": row.seq, "event_type": row.type, "data": row.data,
        "created_at": row.created_at,
    }  # fmt: skip


class _Relay:
    """Feeds one socket from the durable stream and the token streams of open turns."""

    def __init__(self, ctx: KernelContext, ws: WebSocket, run_id: str) -> None:
        self.ctx = ctx
        self.ws = ws
        self.run_id = run_id
        self.out: asyncio.Queue[Message] = asyncio.Queue()
        self.tokens: list[asyncio.Task[None]] = []
        self.followed: dict[str, asyncio.Task[None]] = {}

    async def run(self, after: int) -> None:
        live: asyncio.Queue[EventRow] = asyncio.Queue()

        def listen(row: EventRow) -> None:
            if row.run_id == self.run_id:
                live.put_nowait(row)

        # Listen before reading the store, so no commit falls between the two.
        self.ctx.events.add_listener(listen)
        durable = asyncio.create_task(self._durable(after, live))
        sender = asyncio.create_task(self._send())
        reader = asyncio.create_task(self._until_disconnect())
        tasks = [durable, sender, reader]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self.ctx.events.remove_listener(listen)
            for task in [*tasks, *self.tokens]:
                task.cancel()
            await asyncio.gather(*tasks, *self.tokens, return_exceptions=True)
        if not reader.done() or reader.cancelled():
            # The relay failed while the client was still connected.
            with contextlib.suppress(RuntimeError):
                await self.ws.close(code=_CLOSE_SERVER_ERROR)

    async def _durable(self, after: int, live: asyncio.Queue[EventRow]) -> None:
        last = after
        for row in await self.ctx.store.events.read_after(self.run_id, after):
            last = await self._deliver(row)
        # Turns that started before ``after`` and still run: send their token tails too.
        for turn in await self.ctx.store.turns.list_for_run(self.run_id):
            if turn.status in _OPEN_TURNS:
                await self._follow_tokens(turn.turn_id)
        while True:
            row = await live.get()
            if row.seq > last:
                last = await self._deliver(row)

    async def _deliver(self, row: EventRow) -> int:
        await self.out.put(event_message(row))
        if row.type == TURN_STARTED:
            await self._follow_tokens(str(row.data.get("turn_id", "")))
        return row.seq

    async def _follow_tokens(self, turn_id: str) -> None:
        if turn_id in self.followed and not self.followed[turn_id].done():
            return
        turn = await self.ctx.store.turns.get(self.run_id, turn_id)
        if turn is None or turn.status not in _OPEN_TURNS:
            return
        self.followed[turn_id] = task = asyncio.create_task(self._tokens(turn_id))
        self.tokens.append(task)

    async def _tokens(self, turn_id: str) -> None:
        async for text in self.ctx.tokens.subscribe(turn_id):
            await self.out.put({"type": "token", "turn_id": turn_id, "text": text})

    async def _send(self) -> None:
        while True:
            await self.ws.send_json(await self.out.get())

    async def _until_disconnect(self) -> None:
        while (await self.ws.receive())["type"] != "websocket.disconnect":
            pass


EVENTS_PATH = "/api/v1/runs/{id}/events"
_EVENTS_DOC: dict[str, Any] = {
    "get": {
        "tags": ["events"],
        "summary": "Run event stream (WebSocket)",
        "description": (
            "WebSocket upgrade. Replays durable events after `after`, then streams live "
            "durable events and token deltas until the client closes, also after the run ends. "
            'Durable: {"type": "event", "seq", "event_type", "data", "created_at"}. '
            'Token: {"type": "token", "turn_id", "text"}. An unknown run closes with 4404.'
        ),
        "operationId": "run_events_ws",
        "x-websocket": True,
        "parameters": [
            {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
            {
                "name": "after", "in": "query", "required": False,
                "schema": {"type": "integer", "minimum": 0, "default": 0},
            },
        ],
        "responses": {"101": {"description": "Switching Protocols"}},
    }
}  # fmt: skip


def document_websockets(app: FastAPI) -> None:
    """OpenAPI has no WebSocket operations, so the stream is described as its upgrade GET."""
    build = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            schema = build()
            schema.setdefault("paths", {})[EVENTS_PATH] = _EVENTS_DOC
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]


def events_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["events"])

    @router.websocket("/runs/{id}/events")
    async def run_events(
        ws: WebSocket, run_id: RunId, after: Annotated[int, Query(ge=0)] = 0
    ) -> None:
        await ws.accept()
        if await ctx.store.runs.get(run_id) is None:
            await ws.close(code=CLOSE_UNKNOWN_RUN, reason=f"run {run_id} not found")
            return
        await _Relay(ctx, ws, run_id).run(after)

    return router
