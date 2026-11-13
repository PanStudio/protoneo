"""The decision app's routes under ``/api/v1/apps/decision``.

The UI uploads the record through the kernel ``POST /sources``, then launches here. The
run console, the ledger and the ADR report use the kernel run and report routes. The
panel proposes; the option you choose is stored here, one per run.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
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
