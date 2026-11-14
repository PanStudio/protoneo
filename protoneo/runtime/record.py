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
from protoneo.probes.metrics import RunMetrics, compute_metrics, deliberation_only
from protoneo.runtime.commit import SYSTEM_SPEAKER
from protoneo.runtime.loop import require_run, spec_and_ledger
from protoneo.runtime.memo import RunMemo
from protoneo.store import RunRow, Store, TurnRow

__all__ = ["RunRecord", "closing_decisions", "load_record"]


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
        return closing_decisions(self.spec, self.ledger)


def closing_decisions(spec: RunSpec, ledger: LedgerState) -> dict[str, LedgerEvent]:
    """The latest ``system`` decision per criterion of ``ledger``, in ``spec`` criteria order."""
    latest: dict[str, LedgerEvent] = {}
    for ev in ledger.events:
        if ev.kind == "decision" and ev.speaker == SYSTEM_SPEAKER and ev.criterion_id:
            latest[ev.criterion_id] = ev
    order = [c.criterion_id for c in spec.criteria]
    return {cid: latest[cid] for cid in order if cid in latest}


async def load_record(
    store: Store, run_id: str, *, llm: LLMGateway | None = None, memo: RunMemo | None = None
) -> RunRecord:
    """Everything durable about ``run_id``. ``llm`` supplies model families for diversity;
    ``memo`` supplies the spec and the reduced ledger."""
    run = await require_run(store, run_id)
    spec, ledger_state = await spec_and_ledger(store, run, memo)
    turns = await store.turns.list_for_run(run_id)
    families: dict[str, str] = {}
    if llm is not None:
        for p in spec.participants:
            if p.model:
                families[p.model] = llm.capabilities(p.model).family
    ledger, deliberation = deliberation_only(ledger_state, turns)
    metrics = compute_metrics(ledger, deliberation, spec, families=families)
    return RunRecord(run=run, spec=spec, ledger=ledger_state, turns=turns, metrics=metrics)
