"""The per-node model gate (D-43): no two routes overlap on a single-resident node, a
step swaps once per model, waiting does not count against the request, and other
routes pass through."""

from __future__ import annotations

import asyncio
import random

from protoneo.llm.gateway import TokenCallback
from protoneo.llm.node_gate import PLAN_POSITION, GateWait, NodeGate, NodeSlot
from protoneo.llm.testing import default_model_info
from protoneo.llm.types import ChatMessage, LLMRequest, LLMResult, ModelInfo

A, B, C = "dyn/a", "dyn/b", "dyn/c"
CLOUD = "claude/x"
SLOTS = {A: NodeSlot("dyn", 1), B: NodeSlot("dyn", 1), C: NodeSlot("dyn", 1)}


class Recorder:
    """A gateway that records which routes are in flight at once, and how long each call ran."""

    def __init__(self, seed: int = 0) -> None:
        self.inflight: dict[str, int] = {}
        self.overlaps: list[set[str]] = []
        self.order: list[str] = []
        self.rng = random.Random(seed)

    def capabilities(self, model: str) -> ModelInfo:
        return default_model_info(model)

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        self.inflight[req.model] = self.inflight.get(req.model, 0) + 1
        live = {r for r, n in self.inflight.items() if n and r != CLOUD}
        if len(live) > 1:
            self.overlaps.append(live)
        self.order.append(req.model)
        try:
            await asyncio.sleep(self.rng.uniform(0.001, 0.01))
        finally:
            self.inflight[req.model] -= 1
        return LLMResult(content="{}", model_served=req.model)


def _req(route: str, turn: str = "t") -> LLMRequest:
    return LLMRequest(
        model=route, messages=[ChatMessage(role="user", content="u")], tags={"turn_id": turn}
    )


async def _seat(gate: NodeGate, index: int, route: str, calls: int = 1) -> None:
    PLAN_POSITION.set((0, index))
    for _ in range(calls):
        await gate.generate(_req(route, f"t{index}"))


async def test_a_four_seat_step_over_two_models_swaps_once() -> None:
    inner = Recorder()
    gate = NodeGate(inner, SLOTS)
    async with asyncio.TaskGroup() as group:
        for i, route in enumerate([A, B, A, B]):
            group.create_task(_seat(gate, i, route))
    assert inner.overlaps == []
    assert inner.order == [A, A, B, B]
    assert gate.loads("dyn") == [A, B] and gate.swaps("dyn") == 1


async def test_no_two_routes_ever_overlap_under_random_load() -> None:
    for seed in range(20):
        inner = Recorder(seed)
        gate = NodeGate(inner, SLOTS)
        rng = random.Random(seed)
        async with asyncio.TaskGroup() as group:
            for i in range(9):
                group.create_task(_seat(gate, i, rng.choice([A, B, C]), calls=rng.randint(1, 3)))
        assert inner.overlaps == [], seed


async def test_waiters_go_by_earliest_planned_route_as_a_group() -> None:
    inner = Recorder()
    waits: list[GateWait] = []
    gate = NodeGate(inner, SLOTS, on_wait=waits.append)
    async with asyncio.TaskGroup() as group:
        # A runs; C (planned 3) arrives before B (planned 1), but B goes next, then C.
        group.create_task(_seat(gate, 0, A))
        await asyncio.sleep(0)
        group.create_task(_seat(gate, 3, C))
        group.create_task(_seat(gate, 1, B))
        group.create_task(_seat(gate, 4, B))
    assert inner.order == [A, B, B, C] and gate.swaps("dyn") == 2
    assert sorted(w.route for w in waits if w.waited_s is None) == [B, B, C]
    admitted = [w for w in waits if w.waited_s is not None]
    assert sorted(w.route for w in admitted) == [B, B, C] and min(w.waited_s for w in admitted) >= 0


async def test_two_resident_slots_and_ungated_routes_run_together() -> None:
    inner = Recorder()
    gate = NodeGate(inner, {A: NodeSlot("big", 2), B: NodeSlot("big", 2)})
    await asyncio.gather(*(gate.generate(_req(r)) for r in [A, B, CLOUD, "other/route"]))
    assert gate.swaps("big") == 0 and sorted(inner.order) == sorted([A, B, CLOUD, "other/route"])
    assert any({A, B} <= live for live in inner.overlaps)


async def test_a_cancelled_waiter_leaves_the_queue() -> None:
    inner = Recorder()
    gate = NodeGate(inner, SLOTS)
    first = asyncio.create_task(gate.generate(_req(A)))
    await asyncio.sleep(0)
    waiter = asyncio.create_task(gate.generate(_req(B)))
    await asyncio.sleep(0)
    waiter.cancel()
    await first
    await gate.generate(_req(A))
    assert gate.swaps("dyn") == 0 and inner.order == [A, A]
