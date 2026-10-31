"""Run executors (architecture §12.1, D-18).

``InProcessExecutor`` owns one asyncio task per active run. The local edition
needs no job leases: the run row's status is the queue. ``recover`` resubmits
every run a previous process left ``queued`` or ``running``, and the loop
resumes each from its stored state. Cancelling a task stops the run where it
stands; the caller records what that means (``RunService.cancel`` marks the
run cancelled, a shutdown leaves it for ``recover``).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from typing import Protocol

from protoneo.store import Store

__all__ = ["RECOVERABLE_STATUSES", "Executor", "InProcessExecutor"]

log = logging.getLogger(__name__)

RECOVERABLE_STATUSES: tuple[str, ...] = ("queued", "running", "awaiting_human")

RunFn = Callable[[str], Awaitable[None]]
CrashFn = Callable[[str, Exception], Awaitable[None]]


class Executor(Protocol):
    async def submit(self, run_id: str) -> None: ...
    async def cancel(self, run_id: str) -> None: ...
    async def shutdown(self) -> None: ...


class InProcessExecutor:
    """Runs ``run_fn(run_id)`` in one task per run; ``on_crash`` records failures."""

    def __init__(self, store: Store, run_fn: RunFn, *, on_crash: CrashFn) -> None:
        self._store = store
        self._run_fn = run_fn
        self._on_crash = on_crash
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._again: set[str] = set()

    def task(self, run_id: str) -> asyncio.Task[None] | None:
        """The live task of ``run_id``, if any."""
        task = self._tasks.get(run_id)
        return task if task is not None and not task.done() else None

    async def submit(self, run_id: str) -> None:
        """Start the run's task. If one is live, it makes another pass when it ends."""
        if self.task(run_id) is not None:
            self._again.add(run_id)
            return
        self._tasks[run_id] = asyncio.create_task(self._drive(run_id), name=f"run:{run_id}")

    async def _drive(self, run_id: str) -> None:
        try:
            while True:
                self._again.discard(run_id)
                await self._run_fn(run_id)
                if run_id not in self._again:
                    return
        except Exception as exc:
            log.exception("run %s crashed", run_id)
            await self._on_crash(run_id, exc)
        finally:
            self._again.discard(run_id)

    async def wait(self, run_id: str) -> None:
        """Wait until the run's task, if any, has ended."""
        task = self._tasks.get(run_id)
        if task is not None:
            await asyncio.wait({task})

    async def cancel(self, run_id: str) -> None:
        """Cancel the run's task and wait for it to unwind."""
        self._again.discard(run_id)
        task = self._tasks.pop(run_id, None)
        if task is None or task.done():
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def shutdown(self) -> None:
        """Cancel every task. Their runs stay ``running`` for ``recover``."""
        for run_id in list(self._tasks):
            await self.cancel(run_id)

    async def recover(self) -> list[str]:
        """Resubmit runs a previous process left queued or running. Returns their ids."""
        found: list[str] = []
        for status in RECOVERABLE_STATUSES:
            found += [r.run_id for r in await self._store.runs.list(status=status, limit=10_000)]
        for run_id in sorted(found):
            await self.submit(run_id)
        return sorted(found)
