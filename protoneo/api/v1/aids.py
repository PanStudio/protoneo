"""Paged source aids with explicit extraction and relationship limitations."""

from __future__ import annotations

from typing import Annotated, get_args

from fastapi import APIRouter, Query, Response

from protoneo.api.v1.schemas import SourceId
from protoneo.core.aids import AidKind, AidsPage
from protoneo.runtime.context import KernelContext


def aids_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["sources"])

    @router.get("/sources/{id}/aids")
    async def aids(
        source_id: SourceId,
        response: Response,
        kind: AidKind | None = None,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> AidsPage:
        found = await ctx.sources.aids(source_id)
        totals = {k: len(getattr(found, k)) for k in get_args(AidKind)}
        groups = {
            k: getattr(found, k)[offset : offset + limit] if kind is None or k == kind else []
            for k in totals
        }
        more = any(n > offset + limit for k, n in totals.items() if kind is None or k == kind)
        response.headers["Cache-Control"] = "private, no-cache"
        return AidsPage(
            **found.model_dump(exclude=set(totals)),
            **groups,
            totals=totals,
            offset=offset,
            limit=limit,
            next_offset=offset + limit if more else None,
        )

    return router
