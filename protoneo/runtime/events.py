"""Durable run events plus in-process live fan-out (architecture §12.3).

``EventService.emit`` appends a durable row inside the caller's transaction.
Live delivery must wait for the commit, so writers normally use
``EventService.tx()``: it opens a store transaction, collects the rows emitted
through it, and publishes them to subscribers and listeners only after the
transaction commits. A rolled-back transaction publishes nothing.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager
from typing import Any

from protoneo.core.events import RUN_CANCELLED, RUN_COMPLETED, RUN_FAILED, TURN_WAITING
from protoneo.llm.node_gate import GateWait
from protoneo.store import EventRow, Store, Tx

__all__ = ["TERMINAL_EVENTS", "EventListener", "EventService", "EventTx", "gate_reporter"]

log = logging.getLogger(__name__)

EventListener = Callable[[EventRow], None]

TERMINAL_EVENTS: frozenset[str] = frozenset({RUN_COMPLETED, RUN_FAILED, RUN_CANCELLED})
"""Event types after which a run emits nothing more, so live subscriptions end."""


class EventTx:
    """A store transaction whose emitted events are published after commit."""

    def __init__(self, tx: Tx, service: EventService) -> None:
        self.tx = tx
        self._service = service
        self.emitted: list[EventRow] = []

    async def emit(self, run_id: str, type: str, data: dict[str, Any]) -> EventRow:
        row = await self._service.emit(self.tx, run_id, type, data)
        self.emitted.append(row)
        return row


def gate_reporter(events: EventService) -> Callable[[GateWait], None]:
    """The node gate's callback: a ``turn_waiting`` event when a run's model call starts
    and stops waiting for its node (D-43). Calls without a run, such as the reader's,
    are not reported."""
    pending: set[asyncio.Task[None]] = set()

    async def emit(wait: GateWait) -> None:
        data = {
            "turn_id": wait.tags["turn_id"], "node": wait.node,
            "model": wait.route.split("/", 1)[-1], "route": wait.route,
            "waiting": wait.waited_s is None, "waited_s": wait.waited_s,
        }  # fmt: skip
        async with events.tx() as etx:
            await etx.emit(wait.tags["run_id"], TURN_WAITING, data)

    def report(wait: GateWait) -> None:
        if "run_id" not in wait.tags or "turn_id" not in wait.tags:
            return
        task = asyncio.get_running_loop().create_task(emit(wait))
        pending.add(task)
        task.add_done_callback(pending.discard)

    return report


class EventService:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._subscribers: dict[str, list[asyncio.Queue[EventRow]]] = {}
        self._listeners: list[EventListener] = []

    async def emit(self, tx: Tx, run_id: str, type: str, data: dict[str, Any]) -> EventRow:
        """Append a durable event inside ``tx``. Publishing is the caller's job."""
        return await self._store.events.append(tx, run_id, type, data)

    @asynccontextmanager
    async def tx(self) -> AsyncIterator[EventTx]:
        """A store transaction that publishes its events once it has committed."""
        async with self._store.tx() as tx:
            etx = EventTx(tx, self)
            yield etx
        self.publish(etx.emitted)

    def publish(self, rows: Iterable[EventRow]) -> None:
        """Deliver committed events to live subscribers and listeners."""
        for row in rows:
            for queue in self._subscribers.get(row.run_id, []):
                queue.put_nowait(row)
            for listener in list(self._listeners):
                try:
                    listener(row)
                except Exception:
                    log.exception("event listener failed on %s", row.type)

    def add_listener(self, listener: EventListener) -> None:
        """Call ``listener`` with every committed event of every run."""
        self._listeners.append(listener)

    def remove_listener(self, listener: EventListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    async def subscribe(self, run_id: str, after_seq: int = 0) -> AsyncIterator[EventRow]:
        """Stored events after ``after_seq``, then live ones, until a terminal event."""
        queue: asyncio.Queue[EventRow] = asyncio.Queue()
        self._subscribers.setdefault(run_id, []).append(queue)
        try:
            last = after_seq
            for row in await self._store.events.read_after(run_id, after_seq):
                last = row.seq
                yield row
                if row.type in TERMINAL_EVENTS:
                    return
            while True:
                row = await queue.get()
                if row.seq <= last:
                    continue
                last = row.seq
                yield row
                if row.type in TERMINAL_EVENTS:
                    return
        finally:
            queues = self._subscribers.get(run_id, [])
            if queue in queues:
                queues.remove(queue)
            if not queues:
                self._subscribers.pop(run_id, None)
