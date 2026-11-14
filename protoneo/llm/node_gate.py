"""Per-node model gate (D-43): a node serves at most ``resident_models`` routes at once.

LM Studio and llama.cpp routers swap weights on demand, so two seats cast to two
models on one single-resident node, run concurrently, make the node swap on every
request. ``NodeGate`` wraps a gateway and admits a request only when its route is
resident on its node, or a slot is free, or a resident route has no request in
flight and can be evicted. Waiting requests are admitted grouped by route: the
route whose first waiting request was planned earliest goes first, and every
waiting request for it goes with it, so a step swaps once per model.

The plan position comes from ``PLAN_POSITION``, which the run loop sets per turn;
a request without one (reports, the reader) ranks by arrival after planned ones.
Waiting happens before the inner gateway is called, so it never counts against the
inner request's timeout. Routes outside the slot map, such as subscription routes,
pass straight through. The gate changes when a call runs, never what it returns, so
replay stays exact (rule 14).
"""

from __future__ import annotations

import asyncio
import itertools
import time
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field

from protoneo.llm.gateway import LLMGateway, TokenCallback
from protoneo.llm.types import LLMRequest, LLMResult, ModelInfo

__all__ = ["PLAN_POSITION", "GateWait", "NodeGate", "NodeSlot"]

PLAN_POSITION: ContextVar[tuple[int, int] | None] = ContextVar("plan_position", default=None)
"""``(step_index, index in the step's plan)`` of the turn whose task makes the call."""

_UNPLANNED = (1 << 62, 0)


@dataclass(frozen=True)
class NodeSlot:
    node: str
    resident: int


@dataclass(frozen=True)
class GateWait:
    """A request held at the gate, reported when it starts and when it is admitted."""

    node: str
    route: str
    tags: Mapping[str, str]
    waited_s: float | None = None
    """None when the wait starts; the seconds waited once admitted."""


@dataclass
class _Node:
    resident: int
    inflight: dict[str, int] = field(default_factory=dict)
    """Resident routes, in load order, with their requests in flight."""
    waiting: list[tuple[tuple[int, int], int, str, asyncio.Future[None]]] = field(
        default_factory=list
    )
    swaps: int = 0
    loads: list[str] = field(default_factory=list)


class NodeGate:
    """An ``LLMGateway`` that serializes models per node. ``slots`` maps route to node."""

    def __init__(
        self,
        inner: LLMGateway,
        slots: Mapping[str, NodeSlot],
        *,
        on_wait: Callable[[GateWait], None] | None = None,
    ) -> None:
        self.inner = inner
        self.on_wait = on_wait
        self._slots: dict[str, NodeSlot] = {}
        self._nodes: dict[str, _Node] = {}
        self._ticket = itertools.count()
        self.configure(slots)

    def configure(self, slots: Mapping[str, NodeSlot]) -> None:
        """Replace the route map, as when the active lineup changes. Requests in flight
        and waiting keep their node; a node's residency follows its new size."""
        self._slots = dict(slots)
        for slot in self._slots.values():
            node = self._nodes.setdefault(slot.node, _Node(resident=slot.resident))
            node.resident = slot.resident

    def capabilities(self, model: str) -> ModelInfo:
        return self.inner.capabilities(model)

    def swaps(self, node: str) -> int:
        """Times a route was evicted from ``node`` for another."""
        return self._nodes[node].swaps if node in self._nodes else 0

    def loads(self, node: str) -> list[str]:
        """Routes made resident on ``node``, in order."""
        return list(self._nodes[node].loads) if node in self._nodes else []

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        slot = self._slots.get(req.model)
        if slot is None:
            return await self.inner.generate(req, on_token=on_token)
        node = self._nodes[slot.node]
        await self._enter(node, slot.node, req)
        try:
            return await self.inner.generate(req, on_token=on_token)
        finally:
            self._leave(node, req.model)

    async def _enter(self, node: _Node, name: str, req: LLMRequest) -> None:
        route = req.model
        # A resident route always proceeds, so a step's turns on the loaded model run
        # together; another route queues behind earlier waiters for fairness.
        if (route in node.inflight or not node.waiting) and self._admit(node, route):
            return
        order = PLAN_POSITION.get() or _UNPLANNED
        fut: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        node.waiting.append((order, next(self._ticket), route, fut))
        self._report(GateWait(name, route, req.tags))
        started = time.monotonic()
        self._drain(node)
        try:
            await fut
        except asyncio.CancelledError:
            self._withdraw(node, route, fut)
            raise
        self._report(GateWait(name, route, req.tags, round(time.monotonic() - started, 3)))

    def _admit(self, node: _Node, route: str) -> bool:
        """Count ``route`` in flight if it is resident or can become so now."""
        if route not in node.inflight:
            if len(node.inflight) >= node.resident:
                idle = next((r for r, n in node.inflight.items() if n == 0), None)
                if idle is None:
                    return False
                del node.inflight[idle]
                node.swaps += 1
            node.inflight[route] = 0
            node.loads.append(route)
        node.inflight[route] += 1
        return True

    def _drain(self, node: _Node) -> None:
        """Admit waiting requests, a whole route at a time, earliest planned first."""
        while node.waiting:
            first = min(node.waiting, key=lambda w: (w[0], w[1]))
            route = first[2]
            if not self._admit(node, route):
                return
            node.inflight[route] -= 1  # re-counted per request below
            group = [w for w in node.waiting if w[2] == route]
            node.waiting = [w for w in node.waiting if w[2] != route]
            for _, _, _, fut in group:
                node.inflight[route] += 1
                if not fut.done():
                    fut.set_result(None)

    def _leave(self, node: _Node, route: str) -> None:
        node.inflight[route] -= 1
        self._drain(node)

    def _withdraw(self, node: _Node, route: str, fut: asyncio.Future[None]) -> None:
        before = len(node.waiting)
        node.waiting = [w for w in node.waiting if w[3] is not fut]
        if len(node.waiting) == before:
            # Admitted while being cancelled: give the slot back.
            self._leave(node, route)

    def _report(self, wait: GateWait) -> None:
        if self.on_wait is not None:
            self.on_wait(wait)
