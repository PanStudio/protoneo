"""Start the queued panels of the program queue one at a time.

Queuing a paper launches its job with the run left ``created``, so the queue is simply the
packet jobs whose run is still ``created``. Nothing else records it, which is what lets a
restart carry on: the kernel's recovery resumes only ``queued``, ``running`` and
``awaiting_human`` runs, and this scheduler starts the rest. A panel holds the slot while its
run is ``queued`` or ``running``; a run waiting at the human gate has released the models.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass

from apps.review.analysis import analysis_worker
from apps.review.analysis.store import AnalysisStore
from apps.review.intake.submissions import SubmissionStore
from apps.review.jobs import LaunchRequest, launch
from apps.review.programs.store import ProgramStore
from apps.review.queue.items import facts_of, job_of, latest_jobs
from apps.review.queue.packets import (
    Packet,
    PacketStore,
    ScanReport,
    ingest_packet_pdf,
    packet_pdf,
    scan_packets,
)
from apps.review.queue.stages import failure_of, stage_of
from apps.review.report_worker import ReportWorker
from protoneo.sdk import Conflict, KernelContext, NotFound

__all__ = ["QueueScheduler", "Skipped", "StartResult", "queue_scheduler"]

log = logging.getLogger(__name__)

APP = "review"
STATE_KEY = "review_queue"
_POLL_S = 2.0
_BUSY = ("queued", "running")
_INTERRUPTED_PARSE = "stopped during parsing"


@dataclass(frozen=True)
class Skipped:
    submission_id: str
    reason: str


@dataclass(frozen=True)
class StartResult:
    queued: list[str]
    skipped: list[Skipped]


def queue_scheduler(ctx: KernelContext, worker: ReportWorker) -> QueueScheduler:
    """The one scheduler of this kernel context."""
    scheduler = ctx.app_state.get(STATE_KEY)
    if not isinstance(scheduler, QueueScheduler):
        scheduler = ctx.app_state[STATE_KEY] = QueueScheduler(ctx, worker)
    return scheduler


class QueueScheduler:
    def __init__(
        self, ctx: KernelContext, worker: ReportWorker, poll_s: float = _POLL_S
    ) -> None:
        self._ctx, self._worker, self._poll_s = ctx, worker, poll_s
        self._task: asyncio.Task[None] | None = None
        self._wake = asyncio.Event()
        # A scan, a start and a retry each read then write the queue; one at a time.
        self._lock = asyncio.Lock()

    async def start(self) -> list[str]:
        """Pick up what a stopped server left. Returns the runs still waiting to start."""
        await self._resume_preparing()
        waiting = await self._waiting()
        if waiting:
            self._spawn()
        return waiting

    async def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def scan(self, program_id: str) -> ScanReport:
        async with self._lock:
            return await scan_packets(self._ctx, program_id)

    async def enqueue(self, program_id: str, submission_ids: list[str]) -> StartResult:
        """Launch a job for each ready paper with its run left ``created``, in the given order."""
        program = await ProgramStore(self._ctx).get(program_id)
        if program.status != "confirmed":
            raise Conflict(f"program {program_id!r} is a draft; confirm it before starting")
        queued, skipped = [], []
        async with self._lock:
            jobs = await latest_jobs(self._ctx, program_id)
            for sid in dict.fromkeys(submission_ids):
                reason = await self._unready(program_id, sid, sid in jobs)
                if reason is not None:
                    skipped.append(Skipped(sid, reason))
                    continue
                await self._launch(program_id, sid)
                queued.append(sid)
        self._nudge()
        return StartResult(queued, skipped)

    async def retry(self, program_id: str, submission_id: str) -> None:
        """Redo what failed: a parse, an analysis, a report, or a whole panel as a new job."""
        async with self._lock:
            packet = await PacketStore(self._ctx).get(submission_id)
            if packet is None or packet.program_id != program_id:
                raise NotFound(f"no packet for submission {submission_id!r}")
            jobs = await latest_jobs(self._ctx, program_id)
            job = jobs.get(submission_id)
            submission = await SubmissionStore(self._ctx).get(submission_id)
            source_id = submission.source_ids[0]
            facts = await facts_of(self._ctx, self._worker, submission_id, source_id, job, None)
            failure = failure_of(facts)
            if failure is None:
                raise Conflict(f"submission {submission_id} is {stage_of(facts)}, not failed")
            kind = failure[0]
            if kind == "source":
                await self._reingest(packet, source_id)
            elif kind == "analysis":
                await analysis_worker(self._ctx).ensure(source_id)
            elif kind == "report" and job is not None:
                self._worker.schedule(job.run_id)
            else:
                await self._launch(program_id, submission_id)
        self._nudge()

    async def idle(self) -> None:
        """Wait until nothing is left to start (tests)."""
        while self._task is not None and not self._task.done():
            await asyncio.wait({self._task})

    async def _unready(self, program_id: str, submission_id: str, has_job: bool) -> str | None:
        packet = await PacketStore(self._ctx).get(submission_id)
        if packet is None or packet.program_id != program_id:
            return "not a packet of this program"
        if has_job:
            return "already has a job"
        submission = await SubmissionStore(self._ctx).get(submission_id)
        facts = await facts_of(
            self._ctx, self._worker, submission_id, submission.source_ids[0], None, None
        )
        stage = stage_of(facts)
        return None if stage == "ready" else f"not ready: {stage}"

    async def _launch(self, program_id: str, submission_id: str) -> None:
        await launch(
            self._ctx,
            LaunchRequest(
                submission_id=submission_id, program_id=program_id, role="reviewer",
                chair=True, gates=["assessments"],
            ),
            start=False,
        )  # fmt: skip

    def _nudge(self) -> None:
        self._wake.set()
        self._spawn()

    def _spawn(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._loop())

    async def _waiting(self) -> list[str]:
        """Created runs of packet jobs, oldest job first."""
        tables = self._ctx.store.app(APP)
        rows = await tables.fetchall(
            "SELECT j.* FROM app_review_jobs j JOIN app_review_packets p "
            "ON j.submission_id = p.submission_id ORDER BY j.created_at, j.job_id"
        )
        out = []
        for job in (job_of(r) for r in rows):
            run = await self._ctx.store.runs.get(job.run_id)
            if run is not None and run.status == "created":
                out.append(job.run_id)
        return out

    async def _busy(self) -> bool:
        for status in _BUSY:
            if await self._ctx.store.runs.list(app=APP, status=status, limit=1):
                return True
        return False

    async def _loop(self) -> None:
        while True:
            self._wake.clear()
            try:
                waiting = await self._waiting()
                if not waiting and not self._wake.is_set():
                    return
                if waiting and not await self._busy():
                    await self._ctx.runs.start(waiting[0])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("the program queue could not start its next panel")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self._poll_s)

    async def _resume_preparing(self) -> None:
        """Parse again what a stop interrupted. No parse survives a stop, so a source still
        ``parsing`` here is orphaned, and analysis polls it, so this runs before that resumes."""
        rows = await self._ctx.store.app(APP).fetchall("SELECT * FROM app_review_packets")
        for row in rows:
            packet = Packet(**{k: row[k] for k in row.keys()})
            try:
                await self._resume_packet(packet)
            except Exception:  # one bad packet must not keep the server from starting
                log.exception("could not resume packet %s", packet.packet_key)

    async def _resume_packet(self, packet: Packet) -> None:
        submission = await SubmissionStore(self._ctx).get(packet.submission_id)
        source_id = submission.source_ids[0]
        source = await self._ctx.sources.get(source_id)
        stale = source.status in ("pending", "parsing")
        cut_off = source.status == "failed" and _INTERRUPTED_PARSE in (source.error or "")
        if not stale and not cut_off:
            await self._ensure_analysis(source_id, source.status)
            return
        if stale:
            async with self._ctx.store.tx() as tx:
                await self._ctx.store.sources.update_status(
                    tx, source_id, "failed", error=f"the server {_INTERRUPTED_PARSE}"
                )
        await self._reingest(packet, source_id)

    async def _reingest(self, packet: Packet, old_source_id: str) -> None:
        pdf = packet_pdf(self._ctx, packet)
        source_id = await ingest_packet_pdf(self._ctx, pdf, packet.packet_key)
        if source_id != old_source_id:
            await PacketStore(self._ctx).repoint(packet.submission_id, source_id)
        await analysis_worker(self._ctx).ensure(source_id)

    async def _ensure_analysis(self, source_id: str, source_status: str) -> None:
        """A server killed between the ingest and the analysis left no row to resume."""
        if source_status != "failed" and await AnalysisStore(self._ctx).get(source_id) is None:
            await analysis_worker(self._ctx).ensure(source_id)

