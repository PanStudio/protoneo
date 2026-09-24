"""Filterable ledger queries for tools and probes (architecture §6.5).

Validity, trust and open status are judged as of ``as_of`` (§6.2 "valid at
sequence N"). With a ``view``, results come from the view's own as-of state,
include only events the view may see, and ``speaker`` may be a view label.
"""

from __future__ import annotations

from collections.abc import Collection

from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.ledger.views import SYSTEM_SPEAKER, LedgerView, state_as_of

__all__ = ["query"]


def query(
    state: LedgerState,
    *,
    view: LedgerView | None = None,
    kind: str | Collection[str] | None = None,
    speaker: str | None = None,
    criterion_id: str | None = None,
    tags: Collection[str] | None = None,
    valid: bool | None = None,
    trusted: bool | None = None,
    open: bool | None = None,
    as_of: int | None = None,
) -> list[LedgerEvent]:
    """Events matching every given filter, in sequence order.

    ``kind`` takes one kind or several. ``tags`` keeps events sharing at least
    one tag. ``open=True`` keeps open challenges, questions and corrections;
    ``open=False`` keeps every other event. An unknown ``speaker`` label matches
    nothing.
    """
    base = state_as_of(view.state if view is not None else state, as_of)
    kinds = {kind} if isinstance(kind, str) else None if kind is None else set(kind)
    who = speaker
    if speaker is not None and view is not None and speaker != SYSTEM_SPEAKER:
        who = view.resolve_participant(speaker)
        if who is None:
            return []
    wanted_tags = set(tags) if tags is not None else None
    out: list[LedgerEvent] = []
    for ev in base.events:
        if view is not None and not view.is_visible(ev.event_id):
            continue
        if kinds is not None and ev.kind not in kinds:
            continue
        if who is not None and ev.speaker != who:
            continue
        if criterion_id is not None and ev.criterion_id != criterion_id:
            continue
        if wanted_tags is not None and not wanted_tags & set(ev.tags):
            continue
        if not _status_matches(base, ev.event_id, valid, trusted, open):
            continue
        out.append(ev)
    return out


def _status_matches(
    state: LedgerState,
    event_id: str,
    valid: bool | None,
    trusted: bool | None,
    is_open: bool | None,
) -> bool:
    if valid is not None and state.is_valid(event_id) != valid:
        return False
    if trusted is not None and state.is_trusted(event_id) != trusted:
        return False
    return is_open is None or state.is_open(event_id) == is_open
