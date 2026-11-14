"""Lineup files in ``$PROTONEO_HOME/lineups`` (D-24) and their editing from Settings (D-43).

``GET /lineups`` lists each file, whether it is the active lineup, its roles
with the route, node, family and context window each resolves to, and the
per-node swap warnings of its phase order. A file that fails validation is
listed with its error instead of being hidden. ``GET /lineups/choices`` lists
the models a role can take: every route the gateway serves plus the
subscription models. ``PUT /lineups/{name}`` binds roles to models and saves
the file (a dated ``.bak`` keeps the one it replaces); ``POST
/lineups/{name}/activate`` makes a lineup active for new work without a restart.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from protoneo.api.v1.models import subscription_models
from protoneo.api.v1.schemas import Page
from protoneo.core.errors import NotFound, ProtoNeoError, ValidationFailed
from protoneo.llm.lineup import SUBSCRIPTION_PREFIXES, Lineup
from protoneo.llm.lineup_edit import RoleChoice, assign, phase_plan, save, write_active
from protoneo.llm.types import ModelCapability, ModelInfo
from protoneo.runtime.context import KernelContext

__all__ = [
    "LineupChoices", "LineupFiles", "LineupRole", "LineupSave", "LineupSummary", "ModelChoice",
    "lineups_router",
]


class LineupRole(BaseModel):
    role: str
    model_key: str
    route: str
    thinking: bool
    family: str = ""
    context_window: int | None = None
    node: str = ""


class LineupSummary(BaseModel):
    name: str
    active: bool
    valid: bool
    error: str | None = None
    roles: list[LineupRole] = []
    warnings: list[str] = []
    """Phase orders that make a node swap more than it must (``Lineup.order_conflicts``)."""


class ModelChoice(BaseModel):
    route: str
    kind: Literal["gateway", "subscription"]
    node: str
    family: str = ""
    context_window: int | None = None
    thinking: bool = False
    """Whether the model reports a reasoning mode, so thinking can be turned on."""


class LineupChoices(BaseModel):
    models: list[ModelChoice]
    gateway_error: str | None = None


class LineupSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roles: dict[str, RoleChoice] = Field(default_factory=dict)
    base: str | None = None
    """The lineup to start from; default the file of this name, else the active lineup."""
    activate: bool = False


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
            context_window=binding.context_window, node=binding.node,
        ))  # fmt: skip
    warnings = lineup.order_conflicts(phase_plan(lineup))
    return LineupSummary(name=name, active=active, valid=True, roles=roles, warnings=warnings)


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

    @router.get("/lineups/choices")
    async def list_choices() -> LineupChoices:
        """Every route the gateway serves, asked again, plus the subscription models."""
        return await _choices(ctx)

    @router.put("/lineups/{name}")
    async def save_lineup(name: str, body: LineupSave) -> LineupSummary:
        """Bind roles to models and save the file; ``activate`` also makes it active."""
        data = assign(_base_data(ctx, name, body.base), name, body.roles, _info_for(ctx))
        save(ctx.home, data)
        if body.activate:
            _activate(ctx, name)
        return _summary(ctx, name)

    @router.post("/lineups/{name}/activate")
    async def activate_lineup(name: str) -> LineupSummary:
        """Make ``name`` the lineup new work resolves roles from. A run's seats stay as
        launched; a job keeps the lineup it launched with."""
        _activate(ctx, name)
        return _summary(ctx, name)

    return router


def _base_data(ctx: KernelContext, name: str, base: str | None) -> dict[str, Any]:
    folder = ctx.home / "lineups"
    chosen = base or (name if (folder / f"{name}.yaml").is_file() else None)
    chosen = chosen or (ctx.lineup.name if ctx.lineup is not None else None)
    if chosen is None:
        raise ValidationFailed("no lineup to start from: name a base lineup")
    path = folder / f"{chosen}.yaml"
    if not path.is_file():
        raise NotFound(f"no lineup file at {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValidationFailed(f"lineup {path} is not a mapping")
    return data


def _info_for(ctx: KernelContext) -> Callable[[str], ModelInfo | None]:
    def info(route: str) -> ModelInfo | None:
        if route.startswith(SUBSCRIPTION_PREFIXES):
            return ctx.llm.capabilities(route)
        if ctx.gateway is not None and route in ctx.gateway.served:
            return ctx.gateway.capabilities(route)
        return None

    return info


def _activate(ctx: KernelContext, name: str) -> None:
    lineup = Lineup.load(name, home=ctx.home)
    gateway = ctx.gateway
    if gateway is not None and gateway.served:
        problems = lineup.validate_against(gateway.served)
        if problems:
            raise ValidationFailed(f"lineup {name!r} cannot run on this gateway", errors=problems)
    ctx.lineups.use(lineup)
    write_active(ctx.home, name)


async def _choices(ctx: KernelContext) -> LineupChoices:
    models: list[ModelChoice] = []
    error = None
    gateway = ctx.gateway
    if gateway is not None:
        try:
            await gateway.discover()
        except Exception as exc:  # noqa: BLE001  # the list still shows subscriptions
            error = f"the gateway did not answer: {type(exc).__name__}"
        for route in sorted(gateway.served):
            info = gateway.capabilities(route)
            models.append(ModelChoice(
                route=route, kind="gateway", node=route.split("/", 1)[0], family=info.family,
                context_window=info.max_context or None,
                thinking=ModelCapability.EXTENDED_THINKING in info.capabilities,
            ))  # fmt: skip
    for sub in await subscription_models(ctx):
        models.append(ModelChoice(
            route=sub.route, kind="subscription", node="cloud",
            context_window=sub.context_window, thinking=bool(sub.reasoning_efforts),
        ))  # fmt: skip
    return LineupChoices(models=models, gateway_error=error)
