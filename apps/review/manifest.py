"""The ProtoNeo Review app manifest, registered under the ``protoneo.apps`` entry points.

The router and the startup and shutdown hooks share one ``ReportWorker`` per
kernel context. ``KernelContext`` has no slot for app-owned services, so a
``ReviewApp`` keeps them keyed by context: the router factory and
``on_startup`` get the same worker, and ``on_shutdown`` cancels its builds
and drops it. Nothing is created at import time.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter

from apps.review.api import review_router
from apps.review.policy import ReviewPolicy
from apps.review.report_worker import ReportWorker
from protoneo.sdk import AppManifest, KernelContext, UIPlugin

__all__ = ["ReviewApp", "manifest"]

log = logging.getLogger(__name__)

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
VERSION = "0.3.0"


class ReviewApp:
    def __init__(self) -> None:
        self._workers: dict[int, ReportWorker] = {}

    def worker(self, ctx: KernelContext) -> ReportWorker:
        worker = self._workers.get(id(ctx))
        if worker is None:
            worker = self._workers[id(ctx)] = ReportWorker(ctx)
        return worker

    def router(self, ctx: KernelContext) -> APIRouter:
        return review_router(ctx, self.worker(ctx))

    async def startup(self, ctx: KernelContext) -> None:
        scheduled = await self.worker(ctx).start()
        if scheduled:
            log.info("building missing author reports for %d run(s)", len(scheduled))

    async def shutdown(self, ctx: KernelContext) -> None:
        worker = self._workers.pop(id(ctx), None)
        if worker is not None:
            await worker.close()

    def manifest(self) -> AppManifest:
        return AppManifest(
            name="review",
            display_name="ProtoNeo Review",
            version=VERSION,
            description=(
                "Panel review of papers, theses, proposals, reports and assignments under "
                "reusable programs, with verified citations and an author report."
            ),
            policies={"review": lambda ctx: ReviewPolicy()},
            migrations_dir=MIGRATIONS,
            router=self.router,
            ui=UIPlugin(route_prefix="/review", nav_label="Review", icon="document"),
            on_startup=self.startup,
            on_shutdown=self.shutdown,
        )


manifest = ReviewApp().manifest()
