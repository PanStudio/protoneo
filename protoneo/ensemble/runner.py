"""The ensemble runner (§11): create k varied runs, run them, aggregate their decisions.

A failed run is flagged, never fatal: the aggregates cover the runs that decided. Low
agreement on a criterion is flagged as well, because it tells a human where to look.
"""

from __future__ import annotations

import asyncio
from typing import Any

from protoneo.core.canonical import to_plain
from protoneo.core.clock import now_iso
from protoneo.core.errors import NotFound
from protoneo.core.ids import new_id
from protoneo.core.spec import Criterion, RunSpec
from protoneo.ensemble.spec import CriterionAggregate, EnsembleResult, EnsembleSpec, variants
from protoneo.ensemble.stats import Metric, agreement, iqr, krippendorff_alpha, lower_median
from protoneo.llm.active import ActiveLineup, as_active
from protoneo.llm.lineup import Lineup
from protoneo.runtime.service import RunService
from protoneo.store import EnsembleRow, Store

__all__ = ["LOW_AGREEMENT", "EnsembleRunner", "aggregate"]

LOW_AGREEMENT = 0.5
"""Below this agreement a criterion is flagged ``low_agreement:<criterion_id>``."""


class EnsembleRunner:
    def __init__(
        self, store: Store, runs: RunService, lineup: Lineup | ActiveLineup | None
    ) -> None:
        self._store, self._runs, self._lineups = store, runs, as_active(lineup)

    async def create(self, spec: EnsembleSpec, *, app: str) -> EnsembleResult:
        """Store the ensemble and its k runs in status ``created``."""
        ensemble_id = new_id("ens")
        async with self._store.tx() as tx:
            await self._store.ensembles.insert(
                tx, EnsembleRow(ensemble_id=ensemble_id, spec=to_plain(spec), status="created",
                                created_at=now_iso()),
            )  # fmt: skip
        run_ids = []
        for variant in variants(spec):
            run = await self._runs.create(self._settle(variant), app=app, ensemble_id=ensemble_id)
            run_ids.append(run.run_id)
        return EnsembleResult(
            ensemble_id=ensemble_id, status="created", run_ids=run_ids, aggregates=[]
        )

    async def run(self, ensemble_id: str, *, concurrency: int = 1) -> EnsembleResult:
        """Run every unfinished run, ``concurrency`` at a time, then store the result."""
        run_ids = await self._run_ids(ensemble_id)
        async with self._store.tx() as tx:
            await self._store.ensembles.update(tx, ensemble_id, "running")
        gate = asyncio.Semaphore(max(1, concurrency))

        async def one(run_id: str) -> None:
            async with gate:
                await self._runs.run_until_done(run_id)

        await asyncio.gather(*(one(r) for r in run_ids))
        result = await self.result(ensemble_id)
        async with self._store.tx() as tx:
            await self._store.ensembles.update(
                tx, ensemble_id, result.status, result=result.model_dump(mode="json"),
                finished_at=now_iso(),
            )  # fmt: skip
        return result

    async def result(self, ensemble_id: str) -> EnsembleResult:
        """The aggregates over the ensemble's runs as they stand."""
        run_ids = await self._run_ids(ensemble_id)
        records = [await self._runs.record(r) for r in run_ids]
        flags = [f"panel_failed:{r.run.run_id}" for r in records if r.run.status == "failed"]
        done = all(r.run.status in ("completed", "failed", "cancelled") for r in records)
        criteria = records[0].spec.criteria if records else []
        decisions = [
            {cid: ev.value for cid, ev in r.decisions.items()} if r.run.status == "completed"
            else {} for r in records
        ]  # fmt: skip
        stances = [_final_stances(r) for r in records]
        aggregates = [aggregate(c, [d.get(c.criterion_id) for d in decisions], stances)
                      for c in criteria]  # fmt: skip
        flags += [
            f"low_agreement:{a.criterion_id}"
            for a in aggregates if a.agreement is not None and a.agreement < LOW_AGREEMENT
        ]  # fmt: skip
        status = ("failed" if len(flags) and all(r.run.status == "failed" for r in records)
                  else "completed" if done else "running")  # fmt: skip
        return EnsembleResult(
            ensemble_id=ensemble_id, status=status, run_ids=run_ids, aggregates=aggregates,
            flags=flags,
        )  # fmt: skip

    async def _run_ids(self, ensemble_id: str) -> list[str]:
        if await self._store.ensembles.get(ensemble_id) is None:
            raise NotFound(f"ensemble {ensemble_id!r} not found")
        rows = await self._store.runs.list_for_ensemble(ensemble_id)
        return [r.run_id for r in rows]

    def _settle(self, spec: RunSpec) -> RunSpec:
        """Give each participant whose model changed the request settings of its new model."""
        lineup = self._lineups.current
        if lineup is None:
            return spec
        people = []
        for p in spec.participants:
            found = lineup.binding_for_route(p.model) if p.model else None
            if found is not None:
                route, inference = found
                p = p.model_copy(update={"model": route, "inference": inference})
            people.append(p)
        return spec.model_copy(update={"participants": people})


def _final_stances(record: Any) -> dict[tuple[str, str], Any]:
    """``(criterion_id, seat)`` to the seat's final stance; the seat is its role tag or id."""
    seats = {p.participant_id: p.tags.get("role_id", p.participant_id)
             for p in record.spec.participants}  # fmt: skip
    out: dict[tuple[str, str], Any] = {}
    for c in record.spec.criteria:
        for pid, ev in record.ledger.current_stances(c.criterion_id).items():
            out[(c.criterion_id, seats.get(pid, pid))] = ev.value
    return out


def aggregate(
    criterion: Criterion, values: list[Any], stances: list[dict[tuple[str, str], Any]]
) -> CriterionAggregate:
    """Median, IQR and agreement of the runs' decisions, and alpha over seats when k >= 3."""
    scale = criterion.scale
    lo = float(scale.min) if scale.min is not None else None
    hi = float(scale.max) if scale.max is not None else None
    alpha = None
    if len(stances) >= 3:
        cid = criterion.criterion_id
        seats = sorted({seat for s in stances for (c, seat) in s if c == cid})
        units = [[s.get((cid, seat)) for s in stances] for seat in seats]
        metric: Metric = "interval" if scale.ordered else "nominal"
        alpha = krippendorff_alpha(units, metric)
    return CriterionAggregate(
        criterion_id=criterion.criterion_id, values=values, median=lower_median(values),
        iqr=iqr(values), agreement=agreement(values, lo=lo, hi=hi), alpha=alpha,
    )  # fmt: skip
