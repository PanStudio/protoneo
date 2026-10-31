"""The decision app's routes under ``/api/v1/apps/decision``.

The UI uploads the record through the kernel ``POST /sources``, then launches here. The
run console, the ledger and the ADR report use the kernel run and report routes.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from apps.decision.orchestrate import APP, build_spec
from apps.decision.program import Option, check_options, list_programs, load_program
from protoneo.sdk import KernelContext

__all__ = ["decision_router"]


class LaunchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1)
    options: list[Option]
    program_id: str = "adr"
    seed: int = 0
    title: str | None = None


def decision_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter()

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

    return router
