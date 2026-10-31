"""Ensemble routes (§11, §16): create and run k varied panels, then read their agreement."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter
from pydantic import BaseModel, Field

from protoneo.ensemble.spec import EnsembleResult, EnsembleSpec
from protoneo.runtime.context import KernelContext

__all__ = ["ensembles_router"]


class EnsembleCreate(BaseModel):
    spec: EnsembleSpec
    app: str = "generic"
    concurrency: int = Field(default=1, ge=1, le=16)


def ensembles_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["ensembles"])
    tasks: set[asyncio.Task[EnsembleResult]] = set()

    @router.post("/ensembles", status_code=202)
    async def create_ensemble(body: EnsembleCreate) -> EnsembleResult:
        """Create the runs and start them in the background, ``concurrency`` at a time."""
        created = await ctx.ensembles.create(body.spec, app=body.app)
        task = asyncio.create_task(
            ctx.ensembles.run(created.ensemble_id, concurrency=body.concurrency)
        )
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return created

    @router.get("/ensembles/{ensemble_id}")
    async def get_ensemble(ensemble_id: str) -> EnsembleResult:
        return await ctx.ensembles.result(ensemble_id)

    return router
