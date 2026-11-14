"""Send one section of the reviewer report back to its writer with the human's note.

Each send-back builds a one-section report under its own template id, so the reviewer
report's own revisions and its finished sections stay as they are. The result goes
into the field's ``suggestion``, never its value. Work runs one at a time per server, as
report builds do, because the writer model is shared.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from apps.review.export.offline_forms import plain_text
from apps.review.orchestrate import program_for_run
from apps.review.pinned import run_lineup
from apps.review.reports import template_for
from apps.review.reports.reviewer_report import REVIEWER_REPORT
from apps.review.worksheet.model import CitationView, Suggestion
from protoneo.sdk import Conflict, EventRow, KernelContext, ReportTemplate, now_iso

__all__ = ["SectionReviser", "section_reviser"]

log = logging.getLogger(__name__)

STATE_KEY = "review_reviser"
REVISE_TEMPLATE = f"{REVIEWER_REPORT}.revise"

Sink = Callable[[str, str, Suggestion], Awaitable[None]]
_REWRITE = (
    "{instructions}\n\nThe reviewer read the current text of this section and sent it back "
    "with a request. Rewrite the section so it answers the request and keep everything the "
    "request does not touch.\n\nCurrent text:\n{current}\n\nThe reviewer's request:\n{note}"
)


def section_reviser(ctx: KernelContext) -> SectionReviser:
    found = ctx.app_state.get(STATE_KEY)
    if not isinstance(found, SectionReviser):
        found = ctx.app_state[STATE_KEY] = SectionReviser(ctx)
    return found


class SectionReviser:
    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tasks: dict[tuple[str, str], asyncio.Task[None]] = {}
        self._errors: dict[tuple[str, str], str] = {}
        self._gate = asyncio.Semaphore(1)

    def revising(self, job_id: str, field_id: str) -> bool:
        return (job_id, field_id) in self._tasks

    def error(self, job_id: str, field_id: str) -> str | None:
        return self._errors.get((job_id, field_id))

    def schedule(
        self, job_id: str, run_id: str, field_id: str, section_id: str, note: str, current: str,
        sink: Sink,
    ) -> None:  # fmt: skip
        key = (job_id, field_id)
        if key in self._tasks:
            raise Conflict("this section is already with the report writer")
        self._errors.pop(key, None)
        requested_at = now_iso()
        task = asyncio.get_running_loop().create_task(
            self._run(key, run_id, section_id, note, current, requested_at, sink)
        )
        self._tasks[key] = task
        task.add_done_callback(lambda _: self._tasks.pop(key, None))

    async def idle(self) -> None:
        while self._tasks:
            await asyncio.gather(*list(self._tasks.values()), return_exceptions=True)

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    async def _run(
        self, key: tuple[str, str], run_id: str, section_id: str, note: str, current: str,
        requested_at: str, sink: Sink,
    ) -> None:  # fmt: skip
        job_id, field_id = key
        async with self._gate:
            try:
                suggestion = await self._write(run_id, section_id, note, current, requested_at)
                await sink(job_id, field_id, suggestion)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("revising section %s of run %s failed", section_id, run_id)
                self._errors[key] = f"{type(exc).__name__}: {exc}"

    async def _write(
        self, run_id: str, section_id: str, note: str, current: str, requested_at: str
    ) -> Suggestion:
        ctx = self._ctx
        record = await ctx.runs.record(run_id)
        lineup = run_lineup(ctx, record.spec)
        if lineup is None:
            raise Conflict("a send-back needs a lineup for the report writer")
        program = await program_for_run(ctx, record.spec)
        template = _one_section(template_for(REVIEWER_REPORT, program, lineup), section_id,
                                note, current)  # fmt: skip
        spans = [s for sid in record.spec.sources for s in await ctx.sources.spans(sid)]

        def publish(row: EventRow) -> None:
            ctx.events.publish([row])

        report = await ctx.reports.build(run_id, template, spans=spans, on_event=publish)
        section = report.section(section_id)
        if section is None or section.status != "done":
            raise RuntimeError(section.error if section else "the writer returned nothing")
        return Suggestion(
            text=plain_text(section.body_md), requested_at=requested_at,
            citations=[
                CitationView(span_id=c.span_id, quote=c.quote, verification=c.status)
                for c in section.citations if c.span_id
            ],
        )  # fmt: skip


def _one_section(
    template: ReportTemplate, section_id: str, note: str, current: str
) -> ReportTemplate:
    section = next((s for s in template.sections if s.section_id == section_id), None)
    if section is None:
        raise Conflict(f"the reviewer report has no section {section_id!r}")
    rewrite = section.model_copy(
        update={"instructions": _REWRITE.format(
            instructions=section.instructions.strip(), current=current, note=note.strip()
        )}
    )  # fmt: skip
    return template.model_copy(
        update={"template_id": f"{REVISE_TEMPLATE}.{section_id}", "sections": [rewrite],
                "bindings": []}
    )  # fmt: skip
