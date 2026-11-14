"""The decision app's routes under ``/api/v1/apps/decision``.

The UI uploads the record through the kernel ``POST /sources``, then launches here. The
run console, the ledger and the ADR report use the kernel run and report routes. The
panel proposes; the option you choose is stored here, one per run. ``/overview`` gives
the newest decision runs with your choices, so the shell asks once.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from apps.decision.orchestrate import APP, build_spec
from apps.decision.program import Option, check_options, list_programs, load_program
from protoneo.sdk import Conflict, KernelContext, NotFound, ValidationFailed, now_iso

__all__ = ["decision_router"]


class LaunchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1)
    options: list[Option]
    program_id: str = "adr"
    seed: int = 0
    title: str | None = None


class Choice(BaseModel):
    """The option you chose for a decision run; ``option_id`` is null until you choose."""

    run_id: str
    option_id: str | None = None
    chosen_at: str | None = None


class DecisionRun(BaseModel):
    """A decision run as ``GET /api/v1/runs`` lists it."""

    run_id: str
    workspace_id: str
    app: str
    title: str
    spec_hash: str
    status: str
    stop_reason: str | None
    error: str | None
    parent_run_id: str | None
    ensemble_id: str | None
    usage: dict[str, Any]
    created_at: str
    started_at: str | None
    finished_at: str | None


class Overview(BaseModel):
    """This app's newest runs and every option you chose, in one read."""

    runs: list[DecisionRun]
    choices: list[Choice]


class ChooseBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    option_id: str | None = Field(min_length=1)


def decision_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter()
    tables = ctx.store.app(APP)

    @router.get("/programs")
    async def programs() -> list[dict[str, Any]]:
        return [load_program(p).model_dump(mode="json") for p in list_programs()]

    @router.post("/runs", status_code=201)
    async def launch(body: LaunchBody) -> dict[str, str]:
        """Build the spec from the options, create the run and start it."""
        check_options(body.options)
        program = load_program(body.program_id)
        title = body.title or (await ctx.sources.summary(body.source_id)).title
        spec = build_spec(
            ctx, body.source_id, program=program, options=body.options, seed=body.seed,
            title=title or "Decision record",
        )  # fmt: skip
        run = await ctx.runs.create(spec, app=APP)
        await ctx.runs.start(run.run_id)
        return {"run_id": run.run_id}

    @router.get("/choices")
    async def choices() -> list[Choice]:
        """Every option you have chosen, newest first."""
        rows = await tables.fetchall(
            "SELECT run_id, option_id, chosen_at FROM app_decision_choices ORDER BY chosen_at DESC"
        )
        return [Choice.model_validate(dict(row)) for row in rows]

    @router.get("/overview")
    async def overview(limit: Annotated[int, Query(ge=1, le=500)] = 50) -> Overview:
        """The newest ``limit`` decision runs (``GET /runs?app=decision``'s first page)
        and ``/choices``: what the shell's waiting lane and Home's panel show."""
        rows = await ctx.store.runs.list(app=APP, limit=limit)
        fields = [k for k in DecisionRun.model_fields if k != "title"]
        runs = [
            DecisionRun(**{k: getattr(r, k) for k in fields}, title=str(r.spec.get("title", "")))
            for r in rows
        ]
        return Overview(runs=runs, choices=await choices())

    @router.put("/runs/{run_id}/choice")
    async def choose(run_id: str, body: ChooseBody) -> Choice:
        """Record the option you take once the panel has finished; ``null`` takes it back."""
        run = await ctx.store.runs.get(run_id)
        if run is None or run.app != APP:
            raise NotFound(f"no decision run {run_id!r}")
        if body.option_id is None:
            async with ctx.store.tx() as tx:
                await tables.execute(
                    tx, "DELETE FROM app_decision_choices WHERE run_id = ?", (run_id,)
                )
            return Choice(run_id=run_id)
        if run.status != "completed":
            raise Conflict(f"the panel has not finished; this run is {run.status}")
        options = [str(o.get("option_id")) for o in run.spec.get("meta", {}).get("options", [])]
        if body.option_id not in options:
            raise ValidationFailed(
                f"{body.option_id!r} is not an option of this decision: {', '.join(options)}"
            )
        chosen = Choice(run_id=run_id, option_id=body.option_id, chosen_at=now_iso())
        async with ctx.store.tx() as tx:
            await tables.execute(
                tx, "INSERT OR REPLACE INTO app_decision_choices VALUES (?,?,?)",
                (run_id, chosen.option_id, chosen.chosen_at),
            )
        return chosen

    return router
