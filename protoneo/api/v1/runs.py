"""Run routes: create, control, list, read, and turns (architecture §12.1, §16).

``GET /runs/live`` answers the shell's two standing questions, what waits on
the human and what is running, in one read.

``POST /runs`` takes a ``RunSpec``. Its ``app`` must be a registered app, or
the kernel ``generic`` pseudo-app with the ``generic`` policy, so the kernel
runs with no app installed. Every source the spec names must be ready.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Query

from protoneo.api.v1.schemas import (
    Accepted,
    InterventionRequest,
    LiveRuns,
    Page,
    RunDetail,
    RunId,
    RunOut,
    RunSummary,
    TurnDetail,
    TurnOut,
)
from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.spec import RunSpec
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.protocols.state import TurnSummary
from protoneo.runtime.context import KernelContext
from protoneo.runtime.loop import require_run, spec_and_ledger
from protoneo.runtime.record import closing_decisions
from protoneo.store import RunRow, StepRow, TurnRow

__all__ = [
    "GENERIC_APP",
    "RunRows",
    "check_run_spec",
    "detail_of",
    "run_detail",
    "run_rows",
    "runs_router",
    "turns_of",
]

GENERIC_APP = "generic"
_SCAN_LIMIT = 100_000


async def check_run_spec(ctx: KernelContext, spec: RunSpec) -> None:
    """The spec's app is known and its sources are ready. Raises ``ValidationFailed``."""
    problems: list[str] = []
    if spec.app not in ctx.apps and not (spec.app == GENERIC_APP and spec.policy == "generic"):
        known = sorted(ctx.apps)
        problems.append(
            f"app {spec.app!r} is not registered (registered: {known}); "
            f"use app {GENERIC_APP!r} with policy 'generic' to run without an app"
        )
    for source_id in spec.sources:
        row = await ctx.store.sources.get(source_id)
        if row is None:
            problems.append(f"source {source_id!r} not found")
        elif row.status != "ready":
            problems.append(f"source {source_id!r} is {row.status}, not ready")
    if problems:
        raise ValidationFailed(errors=problems)


async def _artifact(ctx: KernelContext, artifact_id: str | None) -> Any:
    if artifact_id is None:
        return None
    meta = await ctx.store.artifacts.meta(artifact_id)
    text = await ctx.store.artifacts.get_text(artifact_id)
    return json.loads(text) if meta is not None and meta.mime == "application/json" else text


async def _turn(ctx: KernelContext, run_id: str, turn_id: str) -> TurnRow:
    row = await ctx.store.turns.get(run_id, turn_id)
    if row is None:
        raise NotFound(f"turn {turn_id!r} not found in run {run_id!r}")
    return row


async def turns_of(ctx: KernelContext, run_id: str) -> Page[TurnOut]:
    await require_run(ctx.store, run_id)
    return Page(items=[TurnOut.of(t) for t in await ctx.store.turns.list_for_run(run_id)])


@dataclass(frozen=True)
class RunRows:
    """One read of a run: its row, spec, reduced ledger, steps and turns."""

    run: RunRow
    spec: RunSpec
    ledger: LedgerState
    steps: list[StepRow]
    turns: list[TurnRow]


async def run_rows(ctx: KernelContext, run_id: str) -> RunRows:
    run = await require_run(ctx.store, run_id)
    spec, ledger = await spec_and_ledger(ctx.store, run, ctx.runs.memo)
    steps = await ctx.store.steps.list_for_run(run_id)
    turns = await ctx.store.turns.list_for_run(run_id)
    return RunRows(run=run, spec=spec, ledger=ledger, steps=steps, turns=turns)


def detail_of(rows: RunRows) -> RunDetail:
    summary = RunSummary(
        step_count=len(rows.steps),
        turn_counts=dict(sorted(Counter(t.status for t in rows.turns).items())),
        decisions=list(closing_decisions(rows.spec, rows.ledger).values()),
    )
    base = RunOut.of(rows.run).model_dump()
    return RunDetail(**base, spec=rows.spec, summary=summary)


async def run_detail(ctx: KernelContext, run_id: str) -> RunDetail:
    return detail_of(await run_rows(ctx, run_id))


def _page(rows: list[RunRow], cursor: str, limit: int) -> Page[RunOut]:
    ids = [r.run_id for r in rows]
    if cursor not in ids:
        raise ValidationFailed(f"unknown cursor {cursor!r}")
    start = ids.index(cursor) + 1
    items = [RunOut.of(r) for r in rows[start : start + limit]]
    more = start + limit < len(rows)
    return Page(items=items, next_cursor=items[-1].run_id if more and items else None)


async def _first(
    ctx: KernelContext, limit: int, *, app: str | None = None, status: str | None = None
) -> Page[RunOut]:
    """The newest ``limit`` runs: the first page ``GET /runs`` gives."""
    rows = await ctx.store.runs.list(app=app, status=status, limit=limit + 1)
    items = [RunOut.of(r) for r in rows[:limit]]
    return Page(items=items, next_cursor=items[-1].run_id if len(rows) > limit else None)


def runs_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["runs"])

    @router.post("/runs", status_code=201)
    async def create_run(spec: RunSpec) -> RunOut:
        """Validate and store a run in status ``created``. Start it with ``/start``."""
        await check_run_spec(ctx, spec)
        return RunOut.of(await ctx.runs.create(spec, app=spec.app))

    @router.get("/runs")
    async def list_runs(
        app: str | None = None,
        status: str | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 50,
        cursor: str | None = None,
    ) -> Page[RunOut]:
        """Runs newest first. ``next_cursor`` continues the listing."""
        if cursor is None:
            return await _first(ctx, limit, app=app, status=status)
        rows = await ctx.store.runs.list(app=app, status=status, limit=_SCAN_LIMIT)
        return _page(rows, cursor, limit)

    @router.get("/runs/live")
    async def live_runs(limit: Annotated[int, Query(ge=1, le=500)] = 20) -> LiveRuns:
        """Runs awaiting a human and runs running, each the first page of its status."""
        return LiveRuns(
            waiting=await _first(ctx, limit, status="awaiting_human"),
            running=await _first(ctx, limit, status="running"),
        )

    @router.get("/runs/{id}")
    async def get_run(run_id: RunId) -> RunDetail:
        return await run_detail(ctx, run_id)

    async def _after(run_id: str) -> Accepted:
        return Accepted(run_id=run_id, status=(await require_run(ctx.store, run_id)).status)

    @router.post("/runs/{id}/start", status_code=202)
    async def start_run(run_id: RunId) -> Accepted:
        await ctx.runs.start(run_id)
        return await _after(run_id)

    @router.post("/runs/{id}/pause", status_code=202)
    async def pause_run(run_id: RunId) -> Accepted:
        await ctx.runs.pause(run_id)
        return await _after(run_id)

    @router.post("/runs/{id}/resume", status_code=202)
    async def resume_run(run_id: RunId) -> Accepted:
        await ctx.runs.resume(run_id)
        return await _after(run_id)

    @router.post("/runs/{id}/cancel", status_code=202)
    async def cancel_run(run_id: RunId) -> Accepted:
        await ctx.runs.cancel(run_id)
        return await _after(run_id)

    @router.get("/runs/{id}/turns")
    async def list_turns(run_id: RunId) -> Page[TurnOut]:
        return await turns_of(ctx, run_id)

    @router.get("/runs/{id}/turns/{turn_id}")
    async def get_turn(run_id: RunId, turn_id: str) -> TurnDetail:
        """The full turn, with its prompt and transcript artifacts."""
        row = await _turn(ctx, run_id, turn_id)
        return TurnDetail(
            **TurnOut.of(row).model_dump(), request_hash=row.request_hash, output=row.output,
            violations=row.violations, prompt=await _artifact(ctx, row.prompt_artifact),
            transcript=await _artifact(ctx, row.transcript_artifact),
            task=(
                await ctx.runs.human_task(run_id, turn_id)
                if row.status == "awaiting_human"
                else None
            ),
        )  # fmt: skip

    @router.post("/runs/{id}/turns/{turn_id}/response")
    async def respond_to_turn(run_id: RunId, turn_id: str, body: dict[str, Any]) -> TurnSummary:
        """Answer a human turn that awaits a response."""
        return await ctx.runs.respond_human(run_id, turn_id, body)

    @router.post("/runs/{id}/interventions")
    async def intervene(run_id: RunId, body: InterventionRequest) -> LedgerEvent:
        """Add a human intervention to the run's ledger."""
        return await ctx.runs.intervene(run_id, body)

    return router
