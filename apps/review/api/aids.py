"""Reading aids whose interpretation belongs to the review app."""

from typing import Annotated

from fastapi import APIRouter, Query

from apps.review.analysis.aids import ClaimEvidencePage, ClaimMapService
from protoneo.sdk import KernelContext


def aids_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["review"])
    service = ClaimMapService(ctx)

    @router.get("/sources/{source_id}/aids/claims")
    async def claims(
        source_id: str,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> ClaimEvidencePage:
        found = await service.get(source_id)
        total = len(found.claims)
        return ClaimEvidencePage(
            **found.model_dump(exclude={"claims"}),
            claims=found.claims[offset : offset + limit],
            total=total,
            offset=offset,
            limit=limit,
            next_offset=offset + limit if total > offset + limit else None,
        )

    return router
