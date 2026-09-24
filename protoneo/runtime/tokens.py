"""Ephemeral token streams keyed by turn (architecture §12.3).

Tokens are never persisted. ``TokenHub`` keeps a bounded tail per turn so a
subscriber that joins late still sees the most recent chunks, then streams
live chunks until the turn's stream is closed.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import AsyncIterator

__all__ = ["DEFAULT_TAIL", "TokenHub"]

DEFAULT_TAIL = 512


class _Stream:
    def __init__(self, tail: int) -> None:
        self.tail: deque[str] = deque(maxlen=tail)
        self.queues: list[asyncio.Queue[str | None]] = []
        self.closed = False


class TokenHub:
    """Fan-out of token chunks per ``turn_id`` with a bounded replay tail."""

    def __init__(self, tail: int = DEFAULT_TAIL) -> None:
        self._tail = tail
        self._streams: dict[str, _Stream] = {}

    def _stream(self, turn_id: str) -> _Stream:
        stream = self._streams.get(turn_id)
        if stream is None:
            stream = self._streams[turn_id] = _Stream(self._tail)
        return stream

    def publish(self, turn_id: str, chunk: str) -> None:
        stream = self._stream(turn_id)
        if stream.closed:
            # A retried or resumed turn streams again under the same id.
            stream.closed = False
        stream.tail.append(chunk)
        for queue in stream.queues:
            queue.put_nowait(chunk)

    def close(self, turn_id: str) -> None:
        """End the live stream of ``turn_id``. The tail stays for late readers."""
        stream = self._stream(turn_id)
        stream.closed = True
        for queue in stream.queues:
            queue.put_nowait(None)
        stream.queues.clear()

    def discard(self, turn_id: str) -> None:
        """Forget a turn's tail, closing any live subscribers first."""
        if turn_id in self._streams:
            self.close(turn_id)
            del self._streams[turn_id]

    def tail(self, turn_id: str) -> list[str]:
        stream = self._streams.get(turn_id)
        return list(stream.tail) if stream is not None else []

    async def subscribe(self, turn_id: str) -> AsyncIterator[str]:
        """The tail, then live chunks until the stream closes."""
        stream = self._stream(turn_id)
        backlog = list(stream.tail)
        if stream.closed:
            for chunk in backlog:
                yield chunk
            return
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        stream.queues.append(queue)
        try:
            for chunk in backlog:
                yield chunk
            while (live := await queue.get()) is not None:
                yield live
        finally:
            if queue in stream.queues:
                stream.queues.remove(queue)
