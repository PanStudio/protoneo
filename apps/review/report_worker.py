"""Build the reports of review runs in the background.

The worker listens to committed run events. When a review run completes,
including one that ``recover()`` resumed after a restart, it builds the
outputs exactly as the CLI does (``finish_run``): metrics, summary and the
report of the run's role under ``$PROTONEO_HOME/reports/<run_id>/``, with the report
events published to the run's stream. On start it also catches up on
completed review runs whose report is missing. A build a server stop cut off
is marked failed (``interrupted``) by the kernel at startup and waits for a
rebuild request instead of restarting on its own.

Listeners run synchronously on the event loop that commits the event, so
scheduling a task from one is safe. Builds run one at a time because they
share the report writer model.
"""

from __future__ import annotations

import asyncio
import logging

from apps.review.orchestrate import APP, finish_run, program_for_run, role_reports
from protoneo.sdk import EventRow, KernelContext, RunSpec

__all__ = ["ReportWorker"]

log = logging.getLogger(__name__)

RUN_COMPLETED = "run_completed"
BACKFILL_LIMIT = 10_000


class ReportWorker:
    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._templates: dict[str, list[str]] = {}
        self._errors: dict[str, str] = {}
        self._gate = asyncio.Semaphore(1)
        self._listening = False

    async def start(self) -> list[str]:
        """Listen for completed runs and schedule reports that are missing. Returns those."""
        if not self._listening:
            self._ctx.events.add_listener(self._on_event)
            self._listening = True
        runs = await self._ctx.store.runs.list(app=APP, status="completed", limit=BACKFILL_LIMIT)
        missing = [r.run_id for r in runs if await self._needs_report(r.run_id)]
        for run_id in missing:
            self.schedule(run_id)
        return missing

    async def close(self) -> None:
        """Stop listening and cancel builds in flight. A cut-off build is redone on start."""
        if self._listening:
            self._ctx.events.remove_listener(self._on_event)
            self._listening = False
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    def schedule(self, run_id: str, template_id: str | None = None) -> bool:
        """Queue a build of ``template_id``, or of the run's role report, for ``run_id``.
        False if a build for the run is already queued or running."""
        if run_id in self._tasks:
            return False
        self._errors.pop(run_id, None)
        templates = None if template_id is None else [template_id]
        task = asyncio.get_running_loop().create_task(self._build(run_id, templates))
        self._tasks[run_id] = task
        self._templates[run_id] = templates or []
        task.add_done_callback(lambda _: self._done(run_id))
        return True

    def _done(self, run_id: str) -> None:
        self._tasks.pop(run_id, None)
        self._templates.pop(run_id, None)

    def building(self, run_id: str) -> bool:
        return run_id in self._tasks

    def building_templates(self, run_id: str) -> list[str] | None:
        """None when no build for ``run_id`` is queued or running; else the templates it
        builds, empty for the run's role report."""
        return list(self._templates[run_id]) if run_id in self._tasks else None

    def error(self, run_id: str) -> str | None:
        """Why the last build of ``run_id`` failed, if it did."""
        return self._errors.get(run_id)

    async def idle(self) -> None:
        """Wait until no build is queued or running."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks.values()), return_exceptions=True)

    def _on_event(self, row: EventRow) -> None:
        if row.type == RUN_COMPLETED:
            self.schedule(row.run_id)

    async def _needs_report(self, run_id: str) -> bool:
        run = await self._ctx.store.runs.get(run_id)
        if run is None or run.app != APP or run.status != "completed":
            return False
        spec = RunSpec.model_validate(run.spec)
        for template_id in role_reports(await program_for_run(self._ctx, spec), spec):
            if await self._ctx.reports.latest(run_id, template_id) is None:
                return True
        return False

    async def _build(self, run_id: str, templates: list[str] | None) -> None:
        async with self._gate:
            try:
                run = await self._ctx.store.runs.get(run_id)
                if run is None or run.app != APP or run.status != "completed":
                    return
                await finish_run(self._ctx, run_id, templates)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("reports for run %s failed", run_id)
                self._errors[run_id] = f"{type(exc).__name__}: {exc}"
