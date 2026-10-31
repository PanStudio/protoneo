"""Cohort routes: batches and their ranked cohort table, as JSON or CSV."""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse

from apps.review.batch import BatchStore
from apps.review.cohort import Cohort, build_cohort, to_csv
from protoneo.sdk import KernelContext

__all__ = ["cohort_router"]


def cohort_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["review"])

    @router.get("/batches")
    async def list_batches(limit: int = Query(50, ge=1, le=500)) -> list[dict[str, object]]:
        return [b.__dict__ | {"policy_ack": None} for b in await BatchStore(ctx).recent(limit)]

    @router.get("/batches/{batch_id}/cohort")
    async def cohort(batch_id: str, rank_by: str | None = None) -> Cohort:
        return await build_cohort(ctx, batch_id, rank_by=rank_by)

    @router.get("/batches/{batch_id}/cohort.csv", response_class=PlainTextResponse)
    async def cohort_csv(batch_id: str, rank_by: str | None = None) -> PlainTextResponse:
        body = to_csv(await build_cohort(ctx, batch_id, rank_by=rank_by))
        headers = {"Content-Disposition": f'attachment; filename="{batch_id}.csv"'}
        return PlainTextResponse(body, media_type="text/csv", headers=headers)

    return router
