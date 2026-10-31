"""Run batches inside the server, a few submissions at a time.

The server's runs execute on the kernel executor, so a batch only gates how many of its
items run at once and records how each ends. Reports are left to the ``ReportWorker``,
which builds the role's report when each run completes. A server stop cuts a batch off:
its unfinished items are marked ``stopped``, and the kernel resumes their runs on the
next start, but nothing launches the batch's remaining items until someone resumes it.
That keeps a restart from starting model work nobody asked for.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace

from apps.review.batch import TERMINAL, BatchItem, BatchStore, run_batch
from protoneo.sdk import Conflict, KernelContext

__all__ = ["MAX_CONCURRENCY", "BatchRunner", "sync_items"]

log = logging.getLogger(__name__)

MAX_CONCURRENCY = 4


async def _drive(ctx: KernelContext, run_id: str) -> tuple[str, str | None]:
    run = await ctx.runs.run_until_done(run_id)
    return run.status, run.stop_reason


async def sync_items(ctx: KernelContext, items: list[BatchItem]) -> list[BatchItem]:
    """``items`` with the outcome of runs that ended while no runner watched them, saved."""
    store = BatchStore(ctx)
    out = []
    for item in items:
        run = await ctx.store.runs.get(item.run_id) if item.run_id else None
        if run is not None and item.status != "completed" and run.status in TERMINAL:
            done = run.status == "completed"
            error = None if done else (run.stop_reason or run.error or run.status)
            item = replace(item, status="completed" if done else "failed", error=error)
            await store.save(item)
        out.append(item)
    return out


class BatchRunner:
    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._concurrency: dict[str, int] = {}

    def start(self, batch_id: str, concurrency: int) -> None:
        """Run the unfinished items of ``batch_id`` in the background."""
        if batch_id in self._tasks:
            raise Conflict(f"batch {batch_id} is already running")
        level = max(1, min(MAX_CONCURRENCY, concurrency))
        task = asyncio.get_running_loop().create_task(self._run(batch_id, level))
        self._tasks[batch_id] = task
        self._concurrency[batch_id] = level
        task.add_done_callback(lambda _: self._done(batch_id))

    def running(self, batch_id: str) -> int | None:
        """The concurrency of ``batch_id`` while it runs, else None."""
        return self._concurrency.get(batch_id) if batch_id in self._tasks else None

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _done(self, batch_id: str) -> None:
        self._tasks.pop(batch_id, None)
        self._concurrency.pop(batch_id, None)

    async def _run(self, batch_id: str, concurrency: int) -> None:
        try:
            await run_batch(
                self._ctx, batch_id, concurrency=concurrency, drive=_drive,
                say=lambda msg: log.info("batch %s: %s", batch_id, msg),
            )  # fmt: skip
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("batch %s stopped on an error", batch_id)
