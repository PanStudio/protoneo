"""The kernel application factory (architecture §15, §16, §17).

``create_app(ctx, manifests)`` builds the FastAPI app around one
``KernelContext``: problem+json handlers, the token-guarded ``/api/v1``
router with every v2 app router under ``/api/v1/apps/{name}``, the legacy
v0.2 app mounted unchanged at ``/`` (it serves ``/api/*`` and the UI), the
token guard and same-origin CORS. The caller owns the context and closes it;
the app lifespan runs app migrations, marks report builds a stop cut off as
failed (``interrupted``), then runs app startup hooks and run recovery.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from typing import Any

from fastapi import FastAPI

from protoneo import __version__
from protoneo.api.auth import AuthMiddleware, load_or_create_token
from protoneo.api.caching import HttpCacheMiddleware
from protoneo.api.cors import CorsGuard, cors_origins_from_env
from protoneo.api.problems import install_problem_handlers
from protoneo.api.v1 import V1_PREFIX, v1_router
from protoneo.api.v1.events import document_websockets
from protoneo.api.v1.jobs import Jobs
from protoneo.core.errors import ValidationFailed
from protoneo.runtime.context import KernelContext
from protoneo.runtime.manifest import AppManifest, migrate_app, register_app

__all__ = ["create_app", "split_manifests"]

log = logging.getLogger(__name__)


def split_manifests(manifests: Sequence[Any]) -> tuple[list[AppManifest], list[Any]]:
    """Separate v2 manifests from legacy ``protoneo.config`` manifests."""
    v2 = [m for m in manifests if isinstance(m, AppManifest)]
    legacy = [m for m in manifests if not isinstance(m, AppManifest)]
    return v2, legacy


def create_app(
    ctx: KernelContext,
    manifests: Sequence[Any] = (),
    *,
    token: str | None = None,
    legacy: bool = True,
    cors_origins: Sequence[str] | None = None,
) -> FastAPI:
    """Build the server app. ``manifests`` may mix v2 and legacy manifests.

    v2 manifests not yet registered on ``ctx`` are registered here; their
    migrations run in the lifespan. Legacy manifests need ``legacy=True``.
    """
    v2, old = split_manifests(manifests)
    if old and not legacy:
        raise ValidationFailed("legacy app manifests need the legacy app mounted")
    for manifest in v2:
        register_app(ctx, manifest)
    legacy_app = _legacy_app(old) if legacy else None
    jobs = Jobs()
    app = FastAPI(
        title="ProtoNeo", version=__version__, lifespan=_lifespan(ctx, legacy_app, jobs),
        openapi_url=f"{V1_PREFIX}/openapi.json", docs_url=f"{V1_PREFIX}/docs", redoc_url=None,
    )  # fmt: skip
    app.state.token = token or load_or_create_token(ctx.home)
    app.state.ctx = ctx
    install_problem_handlers(app)
    app.include_router(v1_router(ctx, jobs))
    document_websockets(app)
    if legacy_app is not None:
        app.mount("/", legacy_app)
    app.add_middleware(HttpCacheMiddleware)
    app.add_middleware(AuthMiddleware, token=app.state.token)
    origins = cors_origins_from_env() if cors_origins is None else list(cors_origins)
    app.add_middleware(CorsGuard, origins=origins)
    return app


def _legacy_app(manifests: list[Any]) -> FastAPI:
    from protoneo.api.app import create_app as create_legacy_app
    from protoneo.config.schema import ProtoNeoConfig

    return create_legacy_app(ProtoNeoConfig.from_env(), apps=manifests)


def _lifespan(
    ctx: KernelContext, legacy_app: FastAPI | None, jobs: Jobs
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        apps = sorted(ctx.apps.values(), key=lambda manifest: manifest.name)
        for manifest in apps:
            await migrate_app(ctx, manifest)
        interrupted = await ctx.reports.fail_interrupted(lambda row: ctx.events.publish([row]))
        if interrupted:
            log.warning("marked %d report build(s) interrupted by the last stop", len(interrupted))
        async with AsyncExitStack() as stack:
            stack.push_async_callback(jobs.close)
            for manifest in apps:
                if manifest.on_startup is not None:
                    await manifest.on_startup(ctx)
                if manifest.on_shutdown is not None:
                    stack.push_async_callback(manifest.on_shutdown, ctx)
            if legacy_app is not None:
                # Mounted apps get no lifespan of their own; run the legacy hooks here.
                await stack.enter_async_context(legacy_app.router.lifespan_context(legacy_app))
            resumed = await ctx.runs.recover()
            if resumed:
                log.info("resumed %d run(s): %s", len(resumed), ", ".join(resumed))
            yield

    return lifespan
