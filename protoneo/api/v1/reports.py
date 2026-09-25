"""Report and export routes (architecture §10.2, §15.3, §16).

Templates come from the run's app: ``AppManifest.report_templates(ctx, spec)``.
A build runs in the background because a writer takes minutes; each section
commit publishes ``report_section_done`` on the run's event stream, and the
last revision publishes ``report_completed``. A human edit (``PUT``) must name
the latest revision, so an edit made on a stale copy is refused.
"""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Query, Response

from protoneo.api.v1.jobs import Jobs
from protoneo.api.v1.schemas import Page, ReportBuild, ReportEdit, ReportRequest
from protoneo.core.errors import Conflict, NotFound
from protoneo.probes.report_types import Report, ReportTemplate
from protoneo.runtime.context import KernelContext
from protoneo.runtime.export import exporters_for
from protoneo.runtime.loop import require_run
from protoneo.runtime.service import TERMINAL_RUN_STATUSES
from protoneo.store import EventRow

__all__ = ["reports_router", "run_templates"]


async def run_templates(ctx: KernelContext, run_id: str) -> dict[str, ReportTemplate]:
    """The report templates the run's app offers for this run, by id."""
    run = await require_run(ctx.store, run_id)
    manifest = ctx.apps.get(run.app)
    if manifest is None or manifest.report_templates is None:
        return {}
    spec = (await ctx.runs.state(run_id)).spec
    return {t.template_id: t for t in manifest.report_templates(ctx, spec)}


async def _report_of(ctx: KernelContext, run_id: str, report_id: str) -> Report:
    report = await ctx.reports.get(report_id)
    if report.run_id != run_id:
        raise NotFound(f"report {report_id!r} not found in run {run_id!r}")
    return report


async def _build(ctx: KernelContext, run_id: str, template: ReportTemplate) -> None:
    spec = (await ctx.runs.state(run_id)).spec
    spans = [s for sid in spec.sources for s in await ctx.sources.spans(sid)]

    def publish(row: EventRow) -> None:
        ctx.events.publish([row])

    await ctx.reports.build(run_id, template, spans=spans, on_event=publish)


def reports_router(ctx: KernelContext, jobs: Jobs) -> APIRouter:
    router = APIRouter(tags=["reports"])

    @router.post("/runs/{run_id}/reports", status_code=202)
    async def build_report(run_id: str, body: ReportRequest) -> ReportBuild:
        """Start building a new revision of the template's report in the background."""
        run = await require_run(ctx.store, run_id)
        if run.status not in TERMINAL_RUN_STATUSES:
            raise Conflict(f"run {run_id} is {run.status}; reports need a finished run")
        templates = await run_templates(ctx, run_id)
        template = templates.get(body.template_id)
        if template is None:
            raise NotFound(
                f"run {run_id} has no report template {body.template_id!r}",
                templates=sorted(templates),
            )
        key = f"report:{run_id}:{template.template_id}"
        if jobs.running(key):
            raise Conflict(f"report {template.template_id!r} is already building")
        previous = await ctx.reports.latest(run_id, template.template_id)
        jobs.spawn(key, _build(ctx, run_id, template))
        return ReportBuild(
            run_id=run_id, template_id=template.template_id,
            previous_report_id=previous.report_id if previous else None,
        )  # fmt: skip

    @router.get("/runs/{run_id}/reports")
    async def list_reports(run_id: str) -> Page[Report]:
        """The latest revision of every report built for the run."""
        await require_run(ctx.store, run_id)
        return Page(items=await ctx.reports.latest_for_run(run_id))

    @router.get("/runs/{run_id}/reports/{report_id}")
    async def get_report(run_id: str, report_id: str) -> Report:
        return await _report_of(ctx, run_id, report_id)

    @router.put("/runs/{run_id}/reports/{report_id}")
    async def edit_report(run_id: str, report_id: str, body: ReportEdit) -> Report:
        """A human edit. Edited fields and sections are protected from regeneration."""
        report = await _report_of(ctx, run_id, report_id)
        latest = await ctx.reports.latest(run_id, report.template_id)
        if latest is None or latest.report_id != report_id:
            current = latest.report_id if latest else None
            raise Conflict(f"report {report_id} is not the latest revision", latest=current)
        return await ctx.reports.edit(
            run_id, report.template_id, structured_updates=body.structured,
            section_updates=body.sections, edited_by=body.edited_by,
        )  # fmt: skip

    @router.get("/runs/{run_id}/export", response_class=Response)
    async def export_run(
        run_id: str,
        format: Annotated[str, Query(min_length=1)] = "json",
        report_id: str | None = None,
    ) -> Response:
        """The run in the named format: ``json`` (the record) or one the run's app adds."""
        run = await require_run(ctx.store, run_id)
        exporters = exporters_for(ctx, run.app)
        exporter = exporters.get(format)
        if exporter is None:
            raise NotFound(f"no exporter for format {format!r}", formats=sorted(exporters))
        if report_id is not None:
            await _report_of(ctx, run_id, report_id)
        result = await exporter.export(ctx, run_id, report_id=report_id)
        name = re.sub(r"[^A-Za-z0-9._-]", "_", result.filename) or "export"
        disposition = f'attachment; filename="{name}"'
        return Response(
            result.content, media_type=result.mime, headers={"Content-Disposition": disposition}
        )

    return router
