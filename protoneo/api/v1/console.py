"""``GET /api/v1/runs/{id}/console``: what a run's page opens with, in one read.

The run (``/runs/{id}``), its turns, its ledger, its state and each seat's
labels, each in the shape its own route returns, so the run console asks once
where it asked five times, and the ledger is reduced once for all of them.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from protoneo.api.v1.ledger import labels_of, ledger_of, state_of
from protoneo.api.v1.runs import run_detail, turns_of
from protoneo.api.v1.schemas import (
    LabelsOut,
    LedgerEntry,
    Page,
    RunDetail,
    RunId,
    StateOut,
    TurnOut,
)
from protoneo.runtime.context import KernelContext

__all__ = ["RunConsole", "console_router"]


class RunConsole(BaseModel):
    run: RunDetail
    turns: Page[TurnOut]
    ledger: Page[LedgerEntry]
    state: StateOut
    labels: LabelsOut


def console_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["runs"])

    @router.get("/runs/{id}/console")
    async def console(run_id: RunId) -> RunConsole:
        """``/runs/{id}``, ``/turns``, ``/ledger``, ``/state`` and ``/labels`` in one response."""
        run = await run_detail(ctx, run_id)
        turns = await turns_of(ctx, run_id)
        run_state = await ctx.runs.state(run_id)
        return RunConsole(
            run=run, turns=turns, ledger=ledger_of(run_state), state=state_of(run_state),
            labels=labels_of(run_state),
        )  # fmt: skip

    return router
