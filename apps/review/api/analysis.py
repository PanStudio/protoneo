"""Paper analysis routes, mounted at ``/api/v1/apps/review``.

    GET  /sources/{id}/analysis    the analysis; status ``none`` when none was started
    POST /sources/{id}/analysis    starts it if missing or failed, otherwise does nothing (202)
"""

from __future__ import annotations

from fastapi import APIRouter

from apps.review.analysis import PaperAnalysis, analysis_worker
from protoneo.sdk import KernelContext

__all__ = ["analysis_router"]


def analysis_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["review"])

    @router.get("/sources/{source_id}/analysis")
    async def get_analysis(source_id: str) -> PaperAnalysis:
        await ctx.sources.get(source_id)
        return await analysis_worker(ctx).get(source_id)

    @router.post("/sources/{source_id}/analysis", status_code=202)
    async def start_analysis(source_id: str) -> PaperAnalysis:
        await ctx.sources.get(source_id)
        worker = analysis_worker(ctx)
        await worker.ensure(source_id)
        return await worker.get(source_id)

    return router
