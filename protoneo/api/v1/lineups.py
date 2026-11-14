"""``GET /api/v1/lineups``: the lineup files in ``$PROTONEO_HOME/lineups``, read-only (D-24).

Each entry names the file, whether it is the lineup this server runs, and
its roles with the route, family and context window each resolves to. A file
that fails validation is listed with its error instead of being hidden.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from protoneo.api.v1.schemas import Page
from protoneo.core.errors import ProtoNeoError
from protoneo.llm.lineup import Lineup
from protoneo.runtime.context import KernelContext

__all__ = ["LineupRole", "LineupSummary", "lineups_of", "lineups_router"]


class LineupRole(BaseModel):
    role: str
    model_key: str
    route: str
    thinking: bool
    family: str = ""
    context_window: int | None = None


class LineupSummary(BaseModel):
    name: str
    active: bool
    valid: bool
    error: str | None = None
    roles: list[LineupRole] = []


def _summary(ctx: KernelContext, name: str) -> LineupSummary:
    active = ctx.lineup is not None and ctx.lineup.name == name
    try:
        lineup = Lineup.load(name, home=ctx.home)
    except ProtoNeoError as exc:
        errors = getattr(exc, "errors", [])
        detail = "; ".join([exc.detail, *errors]) if errors else exc.detail
        return LineupSummary(name=name, active=active, valid=False, error=detail)
    roles = []
    for role in lineup.roles():
        binding = lineup.resolve(role)
        roles.append(LineupRole(
            role=role, model_key=binding.model_key, route=binding.route,
            thinking=binding.thinking, family=binding.family,
            context_window=binding.context_window,
        ))  # fmt: skip
    return LineupSummary(name=name, active=active, valid=True, roles=roles)


def lineups_of(ctx: KernelContext) -> Page[LineupSummary]:
    folder = ctx.home / "lineups"
    names = sorted(p.stem for p in folder.glob("*.yaml")) if folder.is_dir() else []
    return Page(items=[_summary(ctx, name) for name in names])


def lineups_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["models"])

    @router.get("/lineups")
    async def list_lineups() -> Page[LineupSummary]:
        return lineups_of(ctx)

    return router
