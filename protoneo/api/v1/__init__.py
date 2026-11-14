"""The ``/api/v1`` router (architecture §16).

``v1_router`` is the one mounting point for kernel routes: system, sources,
runs, ledger, reports and export, notes and reader conversations, the run event
WebSocket, settings, models, providers with subscription login, lineups, the
shell's readiness read (health, lineups and sign-ins at once), the batch read
(many GETs in one request), then
every registered v2 app's router under
``/api/v1/apps/{name}``. Every route below it carries ``require_token``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from protoneo.api.auth import require_token
from protoneo.api.v1.aids import aids_router
from protoneo.api.v1.batch import batch_router
from protoneo.api.v1.console import console_router
from protoneo.api.v1.ensembles import ensembles_router
from protoneo.api.v1.events import events_router
from protoneo.api.v1.jobs import Jobs
from protoneo.api.v1.ledger import ledger_router
from protoneo.api.v1.lineups import lineups_router
from protoneo.api.v1.models import models_router
from protoneo.api.v1.probes import probes_router
from protoneo.api.v1.providers import providers_router
from protoneo.api.v1.readiness import readiness_router
from protoneo.api.v1.reading import reading_router
from protoneo.api.v1.reports import reports_router
from protoneo.api.v1.runs import runs_router
from protoneo.api.v1.settings import settings_router
from protoneo.api.v1.sources import sources_router
from protoneo.api.v1.system import system_router
from protoneo.runtime.context import KernelContext

__all__ = ["V1_PREFIX", "v1_router"]

V1_PREFIX = "/api/v1"


def v1_router(ctx: KernelContext, jobs: Jobs | None = None) -> APIRouter:
    """Kernel routes plus the router of every registered v2 app, all behind the token.

    ``jobs`` holds background work such as report builds; the caller closes it.
    """
    router = APIRouter(prefix=V1_PREFIX, dependencies=[Depends(require_token)])
    router.include_router(system_router(ctx))
    router.include_router(sources_router(ctx))
    router.include_router(aids_router(ctx))
    router.include_router(runs_router(ctx))
    router.include_router(ensembles_router(ctx))
    router.include_router(ledger_router(ctx))
    router.include_router(console_router(ctx))
    router.include_router(reports_router(ctx, jobs or Jobs()))
    router.include_router(probes_router(ctx))
    router.include_router(reading_router(ctx))
    router.include_router(events_router(ctx))
    router.include_router(settings_router(ctx.http_transport))
    router.include_router(models_router(ctx))
    router.include_router(providers_router(ctx))
    router.include_router(lineups_router(ctx))
    router.include_router(readiness_router(ctx))
    router.include_router(batch_router())
    for name, manifest in sorted(ctx.apps.items()):
        if manifest.router is not None:
            router.include_router(
                manifest.router(ctx), prefix=f"/apps/{name}", tags=[manifest.display_name]
            )
    return router
