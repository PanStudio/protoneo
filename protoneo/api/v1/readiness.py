"""``GET /api/v1/readiness``: what the shell shows on every page, in one read.

Health, the lineup files and the providers' sign-ins, each in the shape its
own route returns (``/health``, ``/lineups``, ``/providers``), so every page
asks once where it asked three times. Sign-ins are the CLIs' last answer, as
``/providers`` gives them: nothing here waits on a probe that has answered.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from protoneo.api.v1.lineups import LineupFiles, LineupSummary
from protoneo.api.v1.providers import providers_of
from protoneo.api.v1.schemas import Page
from protoneo.api.v1.system import Health, health_of
from protoneo.llm.providers.registry import ProviderRegistry
from protoneo.runtime.context import KernelContext

__all__ = ["Readiness", "readiness_router"]


class Readiness(BaseModel):
    health: Health
    lineups: Page[LineupSummary]
    providers: dict[str, Any]


def readiness_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["system"])
    registry = ProviderRegistry()  # type: ignore[no-untyped-call]  # legacy module
    lineups = LineupFiles(ctx)

    @router.get("/readiness")
    async def readiness() -> Readiness:
        """``/health``, ``/lineups`` and ``/providers`` in one response."""
        providers = await providers_of(ctx, registry)
        return Readiness(health=health_of(ctx), lineups=lineups.page(), providers=providers)

    return router
