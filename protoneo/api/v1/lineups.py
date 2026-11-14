"""``GET /api/v1/lineups``: the lineup files in ``$PROTONEO_HOME/lineups``, read-only (D-24).

Each entry names the file, whether it is the lineup this server runs, and
its roles with the route, family and context window each resolves to. A file
that fails validation is listed with its error instead of being hidden.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from protoneo.api.v1.schemas import Page
from protoneo.core.errors import ProtoNeoError
from protoneo.llm.lineup import Lineup
from protoneo.runtime.context import KernelContext

__all__ = ["LineupFiles", "LineupRole", "LineupSummary", "lineups_router"]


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


class LineupFiles:
    """The lineup files' summaries, each file parsed again only once it changes.

    Every page reads them through ``/readiness``; parsing the YAML was most of that.
    """

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._seen: dict[str, tuple[tuple[int, int], LineupSummary]] = {}

    def page(self) -> Page[LineupSummary]:
        folder = self._ctx.home / "lineups"
        names = sorted(p.stem for p in folder.glob("*.yaml")) if folder.is_dir() else []
        self._seen = {n: seen for n, seen in self._seen.items() if n in names}
        return Page(items=[self._summary(folder, name) for name in names])

    def _summary(self, folder: Path, name: str) -> LineupSummary:
        try:
            st = (folder / f"{name}.yaml").stat()
        except OSError:
            return _summary(self._ctx, name)
        stamp = (st.st_mtime_ns, st.st_size)
        seen = self._seen.get(name)
        if seen is None or seen[0] != stamp:
            seen = self._seen[name] = (stamp, _summary(self._ctx, name))
        active = self._ctx.lineup is not None and self._ctx.lineup.name == name
        summary = seen[1]
        if summary.active != active:
            return summary.model_copy(update={"active": active})
        return summary


def lineups_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["models"])
    files = LineupFiles(ctx)

    @router.get("/lineups")
    async def list_lineups() -> Page[LineupSummary]:
        return files.page()

    return router
