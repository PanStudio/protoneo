"""Background work started by API requests (report builds).

The server owns one ``Jobs`` per app, created by ``create_app`` and closed in
its lifespan, so a request can start work that outlives it without a module
global (rule 3). Closing cancels whatever is still running.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

__all__ = ["Jobs"]

log = logging.getLogger(__name__)


class Jobs:
    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    def running(self, key: str) -> bool:
        task = self._tasks.get(key)
        return task is not None and not task.done()

    def spawn(self, key: str, work: Coroutine[Any, Any, Any]) -> None:
        """Run ``work`` in the background under ``key``; failures are logged."""
        task = asyncio.create_task(work, name=f"job:{key}")
        self._tasks[key] = task

        def finished(done: asyncio.Task[Any]) -> None:
            if self._tasks.get(key) is done:
                del self._tasks[key]
            if not done.cancelled() and done.exception() is not None:
                log.error("background job %s failed", key, exc_info=done.exception())

        task.add_done_callback(finished)

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
