"""Build the analysis of a source in the background, once per source.

The worker follows ``ReportWorker``: one task per source, builds one at a time because they
hold the shared analysis model (D-28), and cancelled builds resume on the next start. A build
waits for the source to parse first, outside the gate, so a slow parse holds up nobody. It
persists after every stage and a restart continues from the first stage not yet done.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from apps.review.analysis.contracts import ORDER, STAGES, StageDef, render_stage
from apps.review.analysis.extract import call_stage, interpret
from apps.review.analysis.models import AnalysisStage, PaperAnalysis, StageId
from apps.review.analysis.store import AnalysisStore, empty_analysis
from apps.review.programs.store import ProgramStore
from protoneo.sdk import (
    KernelContext,
    ModelBinding,
    NotFound,
    Span,
    SpanLookup,
    ValidationFailed,
    check_context_budget,
    now_iso,
    render_source,
)

__all__ = ["ANALYSIS_ROLE", "AnalysisWorker", "analysis_worker"]

log = logging.getLogger(__name__)

ANALYSIS_ROLE = "analysis"
STATE_KEY = "review_analysis"
_POLL_S = 0.1
_SKIPPED = (
    "Skipped: the analysis model is a cloud model and this source belongs to a confidential "
    "program, so it was not sent."
)


def analysis_worker(ctx: KernelContext) -> AnalysisWorker:
    """The one worker of this kernel context."""
    worker = ctx.app_state.get(STATE_KEY)
    if not isinstance(worker, AnalysisWorker):
        worker = ctx.app_state[STATE_KEY] = AnalysisWorker(ctx)
    return worker


def _with_stage(analysis: PaperAnalysis, stage_id: StageId, **fields: Any) -> PaperAnalysis:
    stages = [s.model_copy(update=fields) if s.id == stage_id else s for s in analysis.stages]
    return analysis.model_copy(update={"stages": stages})


def _reopened(analysis: PaperAnalysis) -> list[AnalysisStage]:
    """Stages for another build: finished ones stay, the rest run again."""
    return [
        s if s.status == "done" else AnalysisStage(id=s.id, label=s.label, status="pending")
        for s in analysis.stages
    ]


class AnalysisWorker:
    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._store = AnalysisStore(ctx)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._starting = asyncio.Lock()
        self._gate = asyncio.Semaphore(1)

    async def start(self) -> list[str]:
        """Resume the rows a stopped process left unfinished. Returns their sources."""
        resumed = await self._store.unfinished()
        for source_id in resumed:
            await self.ensure(source_id)
        return resumed

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    async def get(self, source_id: str) -> PaperAnalysis:
        return await self._store.get(source_id) or empty_analysis(source_id)

    async def ensure(self, source_id: str, *, program_id: str | None = None) -> None:
        """Start the build unless it is running or done. ``program_id`` names a program the
        source is about to be submitted under, for the confidentiality check."""
        async with self._starting:
            if source_id in self._tasks:
                return
            existing = await self._store.get(source_id)
            if existing is not None and existing.status == "done":
                return
            await self._store.save(self._opened(source_id, existing))
            task = asyncio.get_running_loop().create_task(self._build(source_id, program_id))
            self._tasks[source_id] = task
            task.add_done_callback(lambda _: self._tasks.pop(source_id, None))

    async def wait(self, source_id: str, *, program_id: str | None = None) -> PaperAnalysis:
        """Start the build if needed and wait for it. Cancelling the wait leaves it running."""
        await self.ensure(source_id, program_id=program_id)
        task = self._tasks.get(source_id)
        if task is not None:
            await asyncio.wait({task})
        return await self.get(source_id)

    async def idle(self) -> None:
        while self._tasks:
            await asyncio.wait(set(self._tasks.values()))

    def _opened(self, source_id: str, existing: PaperAnalysis | None) -> PaperAnalysis:
        if existing is None:
            return empty_analysis(source_id).model_copy(
                update={"status": "waiting", "version": 1, "created_at": now_iso()}
            )
        rebuild = existing.status == "failed"
        return existing.model_copy(
            update={
                "status": "waiting", "stages": _reopened(existing), "error": None,
                "finished_at": None, "version": existing.version + (1 if rebuild else 0),
            }
        )  # fmt: skip

    async def _build(self, source_id: str, program_id: str | None) -> None:
        analysis = await self.get(source_id)
        try:
            reason = await self._source_failure(source_id)
            if reason is not None:
                await self._finish_failed(analysis, ORDER[0], reason)
                return
            analysis = analysis.model_copy(update={"status": "running"})
            await self._store.save(analysis)
            async with self._gate:
                await self._stages(analysis, program_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # a broken build must not take the app down with it
            log.exception("analysis of source %s failed", source_id)
            current = await self.get(source_id)
            stage = next((s.id for s in current.stages if s.status != "done"), ORDER[-1])
            await self._finish_failed(current, stage, f"{type(exc).__name__}: {exc}")

    async def _source_failure(self, source_id: str) -> str | None:
        """Wait until the source is parsed. The reason, if it failed to parse."""
        while True:
            row = await self._ctx.sources.get(source_id)
            if row.status == "failed":
                return f"the source failed to parse: {row.error}"
            if row.status == "ready":
                return None
            await asyncio.sleep(_POLL_S)

    async def _stages(self, analysis: PaperAnalysis, program_id: str | None) -> None:
        binding = self._binding()
        analysis = analysis.model_copy(update={"model": binding.route})
        if await self._withheld(binding, analysis.source_id, program_id):
            stages = [
                AnalysisStage(id=s, label=STAGES[s].label, status="skipped", detail=_SKIPPED)
                for s in ORDER
            ]
            await self._finish(analysis.model_copy(update={"stages": stages}), "done")
            return
        spans = await self._ctx.sources.spans(analysis.source_id)
        for stage_id in ORDER:
            if next(s for s in analysis.stages if s.id == stage_id).status == "done":
                continue
            analysis = await self._stage(analysis, STAGES[stage_id], binding, spans)
            if analysis.status == "failed":
                return
        await self._finish(analysis, "done")

    def _binding(self) -> ModelBinding:
        if self._ctx.lineup is None:
            raise ValidationFailed("paper analysis needs a lineup: set PROTONEO_LINEUP or --lineup")
        return self._ctx.lineup.resolve(ANALYSIS_ROLE)

    async def _withheld(
        self, binding: ModelBinding, source_id: str, program_id: str | None
    ) -> bool:
        """Rule 16. A source with no known program counts as confidential, so a cloud route
        never sees anything nobody cleared."""
        if self._ctx.llm.capabilities(binding.route).locality != "cloud":
            return False
        programs = set(await self._store.programs_of(source_id))
        if program_id is not None:
            programs.add(program_id)
        if not programs:
            return True
        for pid in sorted(programs):
            try:
                program = await ProgramStore(self._ctx).get(pid)
            except NotFound:
                return True
            if program.confidentiality == "confidential":
                return True
        return False

    async def _stage(
        self, analysis: PaperAnalysis, stage: StageDef, binding: ModelBinding, spans: list[Span]
    ) -> PaperAnalysis:
        analysis = _with_stage(analysis, stage.id, status="running")
        await self._store.save(analysis)
        started = time.monotonic()
        usage = dict(analysis.usage)
        try:
            prompt = render_stage(stage, spans, _known_lines(analysis))
            check_context_budget(
                prompt, render_source(spans), context_window=binding.context_window,
                max_tokens=binding.inference.max_tokens,
                model_info=self._ctx.llm.capabilities(binding.route),
            )  # fmt: skip
            output = await call_stage(self._ctx, binding, stage, prompt, usage)
        except Exception as exc:  # the stage is named and what earlier stages found stays
            log.warning("analysis stage %s failed: %s", stage.id, exc)
            failed = analysis.model_copy(update={"usage": usage})
            await self._finish_failed(failed, stage.id, f"{type(exc).__name__}: {exc}")
            return await self.get(analysis.source_id)
        found = interpret(stage, output, SpanLookup(spans), analysis.nodes)
        seconds = round(time.monotonic() - started, 3)
        analysis = _with_stage(analysis, stage.id, status="done", seconds=seconds)
        analysis = analysis.model_copy(
            update={"nodes": found.nodes, "edges": [*analysis.edges, *found.edges],
                    "dropped": analysis.dropped + found.dropped, "usage": usage}
        )  # fmt: skip
        await self._store.save(analysis)
        return analysis

    async def _finish(self, analysis: PaperAnalysis, status: str) -> None:
        await self._store.save(
            analysis.model_copy(update={"status": status, "finished_at": now_iso()})
        )

    async def _finish_failed(self, analysis: PaperAnalysis, stage_id: StageId, why: str) -> None:
        """The analysis is failed with the stage named. Later stages cannot run without it."""
        error = f"{stage_id}: {why}"
        later = ORDER[ORDER.index(stage_id) + 1 :]
        analysis = _with_stage(analysis, stage_id, status="failed", detail=why)
        for other in later:
            analysis = _with_stage(
                analysis, other, status="skipped", detail=f"Not run because {stage_id} failed."
            )
        await self._finish(analysis.model_copy(update={"error": error}), "failed")


def _known_lines(analysis: PaperAnalysis) -> list[str]:
    return [f"{n.node_id} | {n.type} | {n.label}" for n in analysis.nodes]
