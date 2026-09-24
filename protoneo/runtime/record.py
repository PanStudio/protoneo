"""The durable record of one run, read back for summaries, probes and tests.

``load_record`` gathers the run row, its spec, the reduced ledger, the turn
rows (report writer turns included) and the §10.3 metrics in one call. The
metrics cover deliberation turns only, as the report builder's do.
``RunRecord.decisions`` holds the kernel's closing ``system`` decisions, which
are the only numbers a report may show (I-10).
"""

from __future__ import annotations

from dataclasses import dataclass

from protoneo.core.spec import RunSpec
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.llm.gateway import LLMGateway
from protoneo.probes.metrics import RunMetrics, TurnStat, compute_metrics
from protoneo.probes.report_writer import REPORT_PHASE
from protoneo.runtime.commit import SYSTEM_SPEAKER
from protoneo.runtime.loop import load_run_state
from protoneo.store import RunRow, Store, TurnRow

__all__ = ["RunRecord", "load_record"]


@dataclass(frozen=True)
class RunRecord:
    run: RunRow
    spec: RunSpec
    ledger: LedgerState
    turns: list[TurnRow]
    metrics: RunMetrics

    @property
    def decisions(self) -> dict[str, LedgerEvent]:
        """The latest ``system`` decision per criterion, in criteria order."""
        latest: dict[str, LedgerEvent] = {}
        for ev in self.ledger.events:
            if ev.kind == "decision" and ev.speaker == SYSTEM_SPEAKER and ev.criterion_id:
                latest[ev.criterion_id] = ev
        order = [c.criterion_id for c in self.spec.criteria]
        return {cid: latest[cid] for cid in order if cid in latest}


async def load_record(store: Store, run_id: str, *, llm: LLMGateway | None = None) -> RunRecord:
    """Everything durable about ``run_id``. ``llm`` supplies model families for diversity."""
    state = await load_run_state(store, run_id)
    run = await store.runs.get(run_id)
    assert run is not None  # load_run_state raised NotFound otherwise
    turns = await store.turns.list_for_run(run_id)
    families: dict[str, str] = {}
    if llm is not None:
        for p in state.spec.participants:
            if p.model:
                families[p.model] = llm.capabilities(p.model).family
    deliberation = [TurnStat.from_row(t) for t in turns if t.phase != REPORT_PHASE]
    metrics = compute_metrics(state.ledger, deliberation, state.spec, families=families)
    return RunRecord(run=run, spec=state.spec, ledger=state.ledger, turns=turns, metrics=metrics)
