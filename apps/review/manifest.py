"""The ProtoNeo Review app manifest, registered under the ``protoneo.apps`` entry points.

The router and the startup and shutdown hooks share one ``ReportWorker`` per
kernel context, kept in ``ctx.app_state["review"]``: the router factory and
``on_startup`` get the same worker, and ``on_shutdown`` cancels its builds
and drops it. Nothing is created at import time. The app also offers the
author report template for the kernel report routes and Markdown and PDF
exports of that report. The paper analysis worker lives beside the report worker under
its own key, and ``on_startup`` resumes the analyses a stopped server left unfinished.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import APIRouter

from apps.review.analysis import AnalysisWorker, analysis_worker
from apps.review.analysis.worker import STATE_KEY as ANALYSIS_KEY
from apps.review.api import review_router
from apps.review.batch_runner import BatchRunner
from apps.review.export import export_markdown, export_pdf
from apps.review.pinned import run_lineup
from apps.review.policy import ReviewPolicy
from apps.review.programs import validate_program
from apps.review.queue.scheduler import STATE_KEY as QUEUE_KEY
from apps.review.queue.scheduler import QueueScheduler, queue_scheduler
from apps.review.report_worker import ReportWorker
from apps.review.reports import TEMPLATES, template_for
from apps.review.worksheet import SectionReviser
from apps.review.worksheet.revise import STATE_KEY as REVISER_KEY
from protoneo.sdk import (
    AppManifest,
    Exporter,
    ExportResult,
    KernelContext,
    ReportTemplate,
    RunSpec,
    UIPlugin,
)

__all__ = ["ReviewApp", "manifest"]

log = logging.getLogger(__name__)

ExportFn = Callable[..., Awaitable[tuple[str, str, bytes]]]

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
VERSION = "0.3.1"


class _AuthorReportExport:
    """Wraps an author report export function as a kernel ``Exporter``."""

    def __init__(self, fmt: str, mime: str, fn: ExportFn) -> None:
        self.format, self.mime, self._fn = fmt, mime, fn

    async def export(
        self, ctx: KernelContext, run_id: str, *, report_id: str | None
    ) -> ExportResult:
        filename, mime, content = await self._fn(ctx, run_id, report_id=report_id)
        return ExportResult(filename=filename, mime=mime, content=content)


def report_templates(ctx: KernelContext, spec: RunSpec) -> list[ReportTemplate]:
    """Every report the program the run was launched with lists."""
    snapshot = spec.meta.get("program")
    lineup = run_lineup(ctx, spec)
    if lineup is None or not isinstance(snapshot, dict):
        return []
    program = validate_program(snapshot, origin=f"program snapshot of {spec.title!r}")
    return [template_for(t, program, lineup) for t in program.reports if t in TEMPLATES]


def _markdown(ctx: KernelContext) -> Exporter:
    return _AuthorReportExport("markdown", "text/markdown", export_markdown)


def _pdf(ctx: KernelContext) -> Exporter:
    return _AuthorReportExport("pdf", "application/pdf", export_pdf)


class ReviewApp:
    def worker(self, ctx: KernelContext) -> ReportWorker:
        worker = ctx.app_state.get("review")
        if not isinstance(worker, ReportWorker):
            worker = ctx.app_state["review"] = ReportWorker(ctx)
        return worker

    def batches(self, ctx: KernelContext) -> BatchRunner:
        runner = ctx.app_state.get("review_batches")
        if not isinstance(runner, BatchRunner):
            runner = ctx.app_state["review_batches"] = BatchRunner(ctx)
        return runner

    def router(self, ctx: KernelContext) -> APIRouter:
        return review_router(
            ctx, self.worker(ctx), self.batches(ctx), queue_scheduler(ctx, self.worker(ctx))
        )

    async def startup(self, ctx: KernelContext) -> None:
        scheduled = await self.worker(ctx).start()
        if scheduled:
            log.info("building missing reports for %d run(s)", len(scheduled))
        # Before the analyses: those wait on sources, and this restarts interrupted parses.
        waiting = await queue_scheduler(ctx, self.worker(ctx)).start()
        if waiting:
            log.info("resuming a program queue with %d panel(s) still to start", len(waiting))
        resumed = await analysis_worker(ctx).start()
        if resumed:
            log.info("resuming the analysis of %d source(s)", len(resumed))

    async def shutdown(self, ctx: KernelContext) -> None:
        queue = ctx.app_state.pop(QUEUE_KEY, None)
        if isinstance(queue, QueueScheduler):
            await queue.close()
        reviser = ctx.app_state.pop(REVISER_KEY, None)
        if isinstance(reviser, SectionReviser):
            await reviser.close()
        runner = ctx.app_state.pop("review_batches", None)
        if isinstance(runner, BatchRunner):
            await runner.close()
        analysis = ctx.app_state.pop(ANALYSIS_KEY, None)
        if isinstance(analysis, AnalysisWorker):
            await analysis.close()
        worker = ctx.app_state.pop("review", None)
        if isinstance(worker, ReportWorker):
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
            exporters=[_markdown, _pdf],
            report_templates=report_templates,
        )


manifest = ReviewApp().manifest()
