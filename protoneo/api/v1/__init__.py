"""The ``/api/v1`` router (architecture §16).

``v1_router`` is the one mounting point for kernel routes: later slices add
their resource routers (sources, runs, reports) here. Every route below it,
app routes under ``/api/v1/apps/{name}`` included, carries ``require_token``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from protoneo.api.auth import require_token
from protoneo.api.v1.system import system_router
from protoneo.runtime.context import KernelContext

__all__ = ["V1_PREFIX", "v1_router"]

V1_PREFIX = "/api/v1"


def v1_router(ctx: KernelContext) -> APIRouter:
    """Kernel routes plus the router of every registered v2 app, all behind the token."""
    router = APIRouter(prefix=V1_PREFIX, dependencies=[Depends(require_token)])
    router.include_router(system_router(ctx))
    for name, manifest in sorted(ctx.apps.items()):
        if manifest.router is not None:
            router.include_router(
                manifest.router(ctx), prefix=f"/apps/{name}", tags=[manifest.display_name]
            )
    return router
