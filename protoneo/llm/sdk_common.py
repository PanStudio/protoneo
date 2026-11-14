"""What the SDK-backed subscription adapters share.

Each call is a single stateless generation, so a request maps to one system
prompt and one user prompt. Neither SDK accepts a prior tool transcript, which
is why these routes report no native tool calling and refuse a request that
carries tools (rule 12) instead of dropping them.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable

from protoneo.core.errors import ValidationFailed
from protoneo.llm.gateway_litellm import ServedModelMismatch
from protoneo.llm.types import LLMRequest

__all__ = ["Expiring", "checked_served", "request_effort", "split_messages"]

log = logging.getLogger(__name__)

_EFFORTS = frozenset({"low", "medium", "high", "xhigh", "max"})
_OFF = frozenset({"", "none", "off"})
_SNAPSHOT = r"-(?:\d{8}|\d{4}-\d{2}-\d{2})"


def split_messages(req: LLMRequest) -> tuple[str, str]:
    """The system prompt and user prompt for one generation."""
    if req.tools:
        raise ValidationFailed(f"{req.model} has no native tool calling; use pack mode")
    if any(m.images for m in req.messages):
        raise ValidationFailed(f"{req.model} does not accept images through its SDK route")
    system = "\n\n".join(m.content for m in req.messages if m.role == "system")
    rest = [m for m in req.messages if m.role != "system"]
    if any(m.role == "tool" or m.tool_calls for m in rest):
        raise ValidationFailed(f"{req.model} cannot replay a tool transcript")
    if not rest or rest[-1].role != "user":
        raise ValidationFailed(f"a request to {req.model} must end with a user message")
    if len(rest) == 1:
        return system, rest[0].content
    history = "\n".join(f"<{m.role}>\n{m.content}\n</{m.role}>" for m in rest[:-1])
    return system, (
        f"<conversation-history>\n{history}\n</conversation-history>\n\n{rest[-1].content}"
    )


def request_effort(req: LLMRequest) -> str | None:
    """The SDK effort level. Current models cannot turn thinking off, so off asks for low."""
    effort = (req.inference.reasoning_effort or "").strip().lower()
    if effort in _OFF:
        return "low" if req.inference.reasoning_effort is not None else None
    return effort if effort in _EFFORTS else None


def checked_served(route: str, model: str, served: str | None) -> str:
    """The route to record as served once the SDK's report confirms it (rule 11).

    A report naming another model raises, so the recorded route is the model
    the SDK said it ran. A dated snapshot is the same model. An SDK that
    reports nothing yields ``""``, the contract's absent value, and never the
    requested name.
    """
    if not served:
        log.warning("%s: the SDK reported no served model", route)
        return ""
    if served == model:
        return route
    if re.fullmatch(re.escape(model) + _SNAPSHOT, served):
        log.debug("%s served snapshot %s", route, served)
        return route
    raise ServedModelMismatch(
        f"{route} was served by {served!r}; name that model in the route if it is the one you want"
    )


class Expiring[T]:
    """One value loaded on demand and reused for ``ttl_s``. Empty values are not kept.

    Past ``ttl_s`` a read still answers at once with the value it holds and
    reloads it in the background, so a page never waits on a CLI probe it
    has already had an answer to. ``fresh=True`` (an explicit re-check)
    waits for a new load. Reads that overlap share one load.
    """

    def __init__(self, ttl_s: float, load: Callable[[], Awaitable[T]]) -> None:
        self._ttl_s = ttl_s
        self._load = load
        self._value: T | None = None
        self._at = 0.0
        self._loading: asyncio.Task[T] | None = None

    def peek(self) -> T | None:
        return self._value

    async def get(self, *, fresh: bool = False) -> T:
        if fresh:
            return await asyncio.shield(self._start())
        if self._value is None:
            return await asyncio.shield(self._loading or self._start())
        if time.monotonic() - self._at >= self._ttl_s and self._loading is None:
            self._start()
        return self._value

    def _start(self) -> asyncio.Task[T]:
        task = asyncio.create_task(self._fill())
        self._loading = task
        task.add_done_callback(self._settled)
        return task

    async def _fill(self) -> T:
        value = await self._load()
        if value:
            self._value, self._at = value, time.monotonic()
        return value

    def _settled(self, task: asyncio.Task[T]) -> None:
        if self._loading is task:
            self._loading = None
        if not task.cancelled() and (exc := task.exception()) is not None:
            log.warning("reloading a cached value failed: %r", exc)
