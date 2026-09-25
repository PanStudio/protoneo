"""``GET /api/v1/health`` and ``GET /api/v1/apps``."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from protoneo import __version__
from protoneo.api.v1.schemas import Page
from protoneo.runtime.context import KernelContext
from protoneo.runtime.manifest import AppManifest

__all__ = ["AppInfo", "Health", "UIPluginInfo", "system_router"]


class Health(BaseModel):
    status: str
    version: str


class UIPluginInfo(BaseModel):
    route_prefix: str
    nav_label: str
    icon: str


class AppInfo(BaseModel):
    name: str
    display_name: str
    version: str
    description: str
    ui: UIPluginInfo | None


def _info(m: AppManifest) -> AppInfo:
    ui = m.ui
    return AppInfo(
        name=m.name, display_name=m.display_name, version=m.version, description=m.description,
        ui=UIPluginInfo(route_prefix=ui.route_prefix, nav_label=ui.nav_label, icon=ui.icon)
        if ui else None,
    )  # fmt: skip


def system_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["system"])

    @router.get("/health")
    async def health() -> Health:
        return Health(status="ok", version=__version__)

    @router.get("/apps")
    async def apps() -> Page[AppInfo]:
        return Page(items=[_info(m) for _, m in sorted(ctx.apps.items())])

    return router
