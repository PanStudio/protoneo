"""The kernel clock: timezone-aware UTC time, injectable for tests.

Every timestamp the kernel stores comes from ``now()`` or ``now_iso()``. Tests
replace the source with ``use_clock`` (any callable) or ``fixed_clock`` (a
controllable instant). The override lives in a ``ContextVar``, so it is scoped
to the ``with`` block and to the current task.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta

__all__ = ["FixedClock", "fixed_clock", "now", "now_iso", "to_iso", "use_clock"]

ClockSource = Callable[[], datetime]

_source: ContextVar[ClockSource | None] = ContextVar("protoneo_clock", default=None)


def _system_now() -> datetime:
    return datetime.now(UTC)


def now() -> datetime:
    """Current time as an aware UTC ``datetime``."""
    source = _source.get()
    value = source() if source is not None else _system_now()
    if value.tzinfo is None:
        raise ValueError(
            "clock source returned a naive datetime; the kernel requires UTC"
        )
    return value.astimezone(UTC)


def to_iso(value: datetime) -> str:
    """ISO-8601 UTC text with microseconds, the storage format for timestamps."""
    if value.tzinfo is None:
        raise ValueError("to_iso requires an aware datetime")
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def now_iso() -> str:
    """``now()`` formatted by ``to_iso``."""
    return to_iso(now())


@contextmanager
def use_clock(source: ClockSource) -> Iterator[None]:
    """Route ``now()`` through ``source`` inside the block."""
    token = _source.set(source)
    try:
        yield
    finally:
        _source.reset(token)


class FixedClock:
    """A clock that returns ``at`` and moves only when told to.

    With ``tick`` set, every read advances the clock by that amount after
    returning, which gives distinct, ordered timestamps.
    """

    def __init__(self, at: datetime, tick: timedelta = timedelta(0)) -> None:
        if at.tzinfo is None:
            raise ValueError("FixedClock requires an aware datetime")
        self.at = at.astimezone(UTC)
        self.tick = tick

    def __call__(self) -> datetime:
        value = self.at
        self.at = value + self.tick
        return value

    def advance(self, delta: timedelta) -> None:
        self.at = self.at + delta


@contextmanager
def fixed_clock(
    at: datetime | None = None, tick: timedelta = timedelta(0)
) -> Iterator[FixedClock]:
    """Freeze ``now()`` at ``at`` (default 2026-01-01T00:00:00Z) inside the block."""
    clock = FixedClock(at or datetime(2026, 1, 1, tzinfo=UTC), tick)
    with use_clock(clock):
        yield clock
