"""Ledger, state and metrics routes (architecture §6.3, §6.5, §10.3, §16).

``as_of`` reads the ledger as it stood at that sequence number, so validity,
trust and open status are judged at that point (§6.2).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from protoneo.api.v1.schemas import LabelsOut, LedgerEntry, Page, RunId, StanceOut, StateOut
from protoneo.ledger.query import query
from protoneo.ledger.views import LedgerView, state_as_of
from protoneo.probes.metrics import RunMetrics
from protoneo.protocols.state import RunState
from protoneo.runtime.context import KernelContext

__all__ = ["labels_of", "ledger_of", "ledger_router", "state_of"]

AsOf = Annotated[int | None, Query(ge=0, description="Ledger sequence number to read at")]


def ledger_of(
    run_state: RunState,
    as_of: int | None = None,
    *,
    kind: list[str] | None = None,
    speaker: str | None = None,
    criterion: str | None = None,
    valid: bool | None = None,
) -> Page[LedgerEntry]:
    """Ledger events in sequence order, filtered, each with its standing at ``as_of``."""
    state = state_as_of(run_state.ledger, as_of)
    events = query(state, kind=kind, speaker=speaker, criterion_id=criterion, valid=valid)
    return Page(
        items=[
            LedgerEntry(
                **e.model_dump(),
                valid=state.is_valid(e.event_id),
                trusted=state.is_trusted(e.event_id),
                open=state.is_open(e.event_id),
            )  # fmt: skip
            for e in events
        ]
    )


def state_of(run_state: RunState, as_of: int | None = None) -> StateOut:
    """Current stances per criterion and participant, cruxes and open items."""
    spec, state = run_state.spec, state_as_of(run_state.ledger, as_of)
    stances = {
        c.criterion_id: {
            pid: StanceOut(
                event_id=ev.event_id, seq=ev.seq, value=ev.value, confidence=ev.confidence
            )
            for pid, ev in state.current_stances(c.criterion_id).items()
        }
        for c in spec.criteria
    }
    open_items = {
        p.participant_id: [e.event_id for e in state.open_items(p.participant_id)]
        for p in spec.participants
    }
    return StateOut(
        as_of_seq=state.seq, stances=stances, cruxes=state.cruxes(spec.criteria),
        open_items={k: v for k, v in open_items.items() if v},
    )  # fmt: skip


def labels_of(run_state: RunState) -> LabelsOut:
    """For each participant, the labels its view gave the others, to participant IDs.

    A participant's text names the others by these labels, so a reader of that
    text resolves them in the writer's view, not in any shared one.
    """
    spec, state = run_state.spec, run_state.ledger
    viewers: dict[str, dict[str, str]] = {}
    for p in spec.participants:
        view = LedgerView.build(
            state, viewer_id=p.participant_id, visibility="anonymized",
            participants=spec.participants, seed=spec.seed,
        )  # fmt: skip
        viewers[p.participant_id] = {
            label: pid
            for label, pid in view.label_to_participant.items()
            if pid != p.participant_id
        }
    return LabelsOut(viewers=viewers)


def ledger_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["ledger"])

    @router.get("/runs/{id}/ledger")
    async def ledger(
        run_id: RunId,
        as_of: AsOf = None,
        kind: Annotated[list[str] | None, Query()] = None,
        speaker: str | None = None,
        criterion: str | None = None,
        valid: bool | None = None,
    ) -> Page[LedgerEntry]:
        """Ledger events in sequence order, filtered, each with its standing at ``as_of``."""
        return ledger_of(
            await ctx.runs.state(run_id), as_of,
            kind=kind, speaker=speaker, criterion=criterion, valid=valid,
        )  # fmt: skip

    @router.get("/runs/{id}/state")
    async def ledger_state(run_id: RunId, as_of: AsOf = None) -> StateOut:
        """Current stances per criterion and participant, cruxes and open items."""
        return state_of(await ctx.runs.state(run_id), as_of)

    @router.get("/runs/{id}/labels")
    async def labels(run_id: RunId) -> LabelsOut:
        """For each participant, the labels its view gave the others, to participant IDs.

        A participant's text names the others by these labels, so a reader of that
        text resolves them in the writer's view, not in any shared one.
        """
        return labels_of(await ctx.runs.state(run_id))

    @router.get("/runs/{id}/metrics")
    async def metrics(run_id: RunId) -> RunMetrics:
        """The §10.3 metrics over the run's deliberation turns."""
        return (await ctx.runs.record(run_id)).metrics

    return router
