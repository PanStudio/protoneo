"""Ledger performance budgets (architecture §21): reduce 10k events < 50 ms, apply < 0.2 ms.

Runs only when selected with ``-m perf``, so timing noise never breaks the unit suite.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from protoneo.ledger.reducer import apply, reduce
from protoneo.ledger.types import LedgerEvent

pytestmark = pytest.mark.perf

T0 = datetime(2026, 1, 1, tzinfo=UTC)
SPEAKERS = [f"p{i}" for i in range(6)]
KINDS = ["claim"] * 4 + ["evidence", "support", "challenge", "question", "answer"] + [
    "concession", "retract", "correction", "stance", "stance", "ruling", "note",
]  # fmt: skip


@pytest.fixture(autouse=True)
def _only_when_selected(request: pytest.FixtureRequest) -> None:
    if "perf" not in (request.config.getoption("markexpr") or ""):
        pytest.skip("perf budgets run with -m perf")


def _synthetic(n: int, start: int = 1) -> list[LedgerEvent]:
    rng = random.Random(7)
    events: list[LedgerEvent] = []
    for seq in range(start, start + n):
        kind = rng.choice(KINDS)
        prior = seq - start
        targets = [f"e{rng.randint(start, seq - 1)}"] if prior and kind != "claim" else []
        events.append(LedgerEvent(
            run_id="r1", seq=seq, event_id=f"e{seq}", local_id="x", kind=kind,
            speaker=rng.choice(SPEAKERS), targets=targets, created_at=T0,
            addressed_to=[rng.choice(SPEAKERS)] if kind in ("challenge", "question") else [],
            criterion_id=f"k{rng.randint(1, 4)}" if kind == "stance" else None,
            value=rng.randint(1, 5) if kind == "stance" else None,
            ext={"outcome": "overturned"} if kind == "ruling" else {},
            verification=rng.choice(["verified", "unverified", "not_applicable"]),
        ))  # fmt: skip
    return events


def _best_of(runs: int, fn: Callable[[], object]) -> float:
    best = float("inf")
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t)
    return best


def test_reduce_10k_under_50ms() -> None:
    events = _synthetic(10_000)
    seconds = _best_of(5, lambda: reduce(events, adjudicators={"p0"}))
    print(f"reduce 10k events: {seconds * 1000:.1f} ms")
    assert seconds < 0.050


def test_apply_under_200us_on_a_10k_ledger() -> None:
    state = reduce(_synthetic(10_000), adjudicators={"p0"})
    more = _synthetic(1_000, start=10_001)

    def run() -> None:
        s = state
        for e in more:
            s = apply(s, e)

    per_event = _best_of(3, run) / len(more)
    print(f"apply one event: {per_event * 1e6:.1f} us")
    assert per_event < 0.0002
