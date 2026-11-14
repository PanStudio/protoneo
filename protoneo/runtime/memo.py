"""Parsed specs and reduced ledgers kept between reads of the same runs.

A run's spec is fixed when the run is created and its ledger only grows (I-3;
the table's triggers refuse UPDATE and DELETE). So a spec parsed once per
``spec_hash`` stays valid, and a ledger reduced up to ``seq`` needs only the
rows after ``seq`` folded in. Each read still asks the store for those rows, so
a state is never older than the committed ledger. Both maps are bounded and
drop the least recently used entry first. ``RunService`` owns one memo (rule 3).
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Sequence
from itertools import chain
from typing import TypeVar

from protoneo.core.spec import RunSpec
from protoneo.ledger.reducer import apply, reduce
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.runtime.commit import event_from_row
from protoneo.store import RunRow, Store

__all__ = ["RunMemo"]

_V = TypeVar("_V")

_REDUCE_ABOVE = 32
"""New events past which a full reduce of the cached events beats applying one by one."""


def adjudicators(spec: RunSpec) -> list[str]:
    return [p.participant_id for p in spec.participants if "adjudicate" in p.capabilities]


class RunMemo:
    def __init__(self, store: Store, *, size: int = 512) -> None:
        self._store = store
        self._size = size
        self._specs: OrderedDict[str, RunSpec] = OrderedDict()
        self._ledgers: OrderedDict[str, LedgerState] = OrderedDict()

    def spec(self, run: RunRow) -> RunSpec:
        """``run.spec`` validated, once per ``spec_hash``."""
        spec = self._get(self._specs, run.spec_hash)
        if spec is None:
            spec = RunSpec.model_validate(run.spec)
            self._put(self._specs, run.spec_hash, spec)
        return spec

    async def ledger(self, run: RunRow) -> LedgerState:
        return (await self.ledgers([run]))[run.run_id]

    async def ledgers(self, runs: Sequence[RunRow]) -> dict[str, LedgerState]:
        """The current reduced ledger of each run, in one store read."""
        known = {r.run_id: self._get(self._ledgers, r.run_id) for r in runs}
        fresh = await self._store.ledger.read_after_many(
            {rid: s.seq if s is not None else 0 for rid, s in known.items()}
        )
        out: dict[str, LedgerState] = {}
        for run in runs:
            rid = run.run_id
            if rid in out:
                continue
            events = [event_from_row(r) for r in fresh.get(rid, [])]
            state = self._extend(known[rid], events, run)
            if state is not known[rid]:
                self._put(self._ledgers, rid, state)
            out[rid] = state
        return out

    def _extend(
        self, state: LedgerState | None, events: list[LedgerEvent], run: RunRow
    ) -> LedgerState:
        if state is None or len(events) > _REDUCE_ABOVE:
            prior: Iterable[LedgerEvent] = state.events if state is not None else ()
            return reduce(chain(prior, events), adjudicators=adjudicators(self.spec(run)))
        for ev in events:
            state = apply(state, ev)
        return state

    def _get(self, cache: OrderedDict[str, _V], key: str) -> _V | None:
        value = cache.get(key)
        if value is not None:
            cache.move_to_end(key)
        return value

    def _put(self, cache: OrderedDict[str, _V], key: str, value: _V) -> None:
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > self._size:
            cache.popitem(last=False)
