"""The ledger reducer: fold committed events into a ``LedgerState`` (architecture §6.2, §6.3).

``reduce`` and ``apply`` share one step function, so ``reduce(events)`` equals
folding ``apply`` over the same events. ``reduce`` runs the step over a single
set of transient writers and freezes them once; ``apply`` opens writers over
the previous state, runs one step and freezes, copying only touched buckets.

The step never looks ahead: an event only changes the derived status of
events already in the ledger. Events with unknown targets, and rule events
spoken by the wrong participant, leave the state unchanged apart from being
recorded. Validation (§8.6) rejects those before commit; the reducer stays
total so replay of any stored ledger never fails.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from protoneo.core.errors import Conflict
from protoneo.ledger.state import LedgerState, TableWriter
from protoneo.ledger.types import ITEM_KINDS, LedgerEvent

__all__ = ["apply", "reduce"]

_Handler = Callable[[TableWriter, LedgerEvent, frozenset[str]], None]


def reduce(events: Iterable[LedgerEvent], *, adjudicators: Iterable[str] = ()) -> LedgerState:
    """Build the state of a ledger from its events in sequence order.

    ``adjudicators`` are the participants with the ``adjudicate`` capability;
    see ``LedgerState``.
    """
    base = LedgerState(adjudicators=adjudicators)
    judges = base.adjudicators
    writer = TableWriter.over(base._tables)
    log: list[LedgerEvent] = []
    last = 0
    for ev in events:
        _check_order(last, ev, writer)
        _step(writer, ev, judges)
        log.append(ev)
        last = ev.seq
    return LedgerState._derive(base, log, writer.freeze())


def apply(state: LedgerState, event: LedgerEvent) -> LedgerState:
    """Return a new state with ``event`` appended. ``state`` itself is unchanged."""
    writer = TableWriter.over(state._tables)
    _check_order(state.seq, event, writer)
    _step(writer, event, state.adjudicators)
    # Later states share the log list and read only their own prefix. Appending
    # in place is safe when this state is the tip; a branch copies its prefix.
    log = state._log
    if state._count != len(log):
        log = log[: state._count]
    log.append(event)
    return LedgerState._derive(state, log, writer.freeze())


def _check_order(last_seq: int, ev: LedgerEvent, writer: TableWriter) -> None:
    if ev.seq <= last_seq:
        raise Conflict(f"ledger event seq {ev.seq} does not follow seq {last_seq}")
    if ev.event_id in writer.by_id:
        raise Conflict(f"ledger event {ev.event_id!r} is already in the ledger")


def _step(w: TableWriter, ev: LedgerEvent, adjudicators: frozenset[str]) -> None:
    w.by_id.set(ev.event_id, ev)
    if ev.kind == "stance" and ev.criterion_id is not None:
        w.append_stance((ev.speaker, ev.criterion_id), ev.event_id)
    elif ev.kind in ITEM_KINDS:
        for participant in _addressees(w, ev):
            w.append_inbox(participant, ev.event_id)
    handler = _HANDLERS.get(ev.kind)
    if handler is not None:
        handler(w, ev, adjudicators)


def _addressees(w: TableWriter, item: LedgerEvent) -> list[str]:
    """Explicit addressees, or else the speakers of a challenge's or correction's targets."""
    if item.addressed_to:
        return list(dict.fromkeys(item.addressed_to))
    if item.kind == "question":
        return []
    speakers = (t.speaker for t in _targets(w, item))
    return [p for p in dict.fromkeys(speakers) if p != item.speaker]


def _targets(w: TableWriter, ev: LedgerEvent) -> list[LedgerEvent]:
    found = (w.by_id.get(t) for t in ev.targets)
    return [t for t in found if t is not None]


def _closes(w: TableWriter, item: LedgerEvent, closer: LedgerEvent) -> bool:
    """An answer or concession closes an item when an addressee speaks it.

    An item with no addressees can be closed by anyone other than its speaker.
    """
    addressees = _addressees(w, item)
    if addressees:
        return closer.speaker in addressees
    return closer.speaker != item.speaker


def _on_retract(w: TableWriter, ev: LedgerEvent, _: frozenset[str]) -> None:
    # Rule 1: only the speaker can retract their own event.
    for target in _targets(w, ev):
        if target.speaker == ev.speaker:
            w.invalid.set_new(target.event_id, ev.event_id)


def _on_concession(w: TableWriter, ev: LedgerEvent, _: frozenset[str]) -> None:
    for item in _targets(w, ev):
        if item.kind in ITEM_KINDS and _closes(w, item, ev):
            w.closed.set_new(item.event_id, ev.event_id)
        if item.kind not in ("challenge", "correction"):
            continue
        # Rule 2: conceding a challenge or correction invalidates the conceder's own
        # events among its targets, and a conceded correction replaces them.
        for disputed in _targets(w, item):
            if disputed.speaker != ev.speaker:
                continue
            w.invalid.set_new(disputed.event_id, ev.event_id)
            if item.kind == "correction":
                w.replacement.set_new(disputed.event_id, item.event_id)


def _on_answer(w: TableWriter, ev: LedgerEvent, _: frozenset[str]) -> None:
    for item in _targets(w, ev):
        if item.kind in ITEM_KINDS and _closes(w, item, ev):
            w.closed.set_new(item.event_id, ev.event_id)


def _on_ruling(w: TableWriter, ev: LedgerEvent, adjudicators: frozenset[str]) -> None:
    overturns = ev.ext.get("outcome") == "overturned" and ev.speaker in adjudicators
    for target in _targets(w, ev):
        if target.kind in ITEM_KINDS:
            w.closed.set_new(target.event_id, ev.event_id)
        if overturns:
            # Rule 3: an adjudicator's overturning ruling invalidates its targets.
            w.invalid.set_new(target.event_id, ev.event_id)


def _on_backing(w: TableWriter, ev: LedgerEvent, _: frozenset[str]) -> None:
    # Support or evidence lends trust only when verified and from another participant.
    if ev.verification != "verified":
        return
    for target in _targets(w, ev):
        if target.speaker != ev.speaker:
            w.append_backer(target.event_id, ev.event_id)


_HANDLERS: dict[str, _Handler] = {
    "retract": _on_retract,
    "concession": _on_concession,
    "answer": _on_answer,
    "ruling": _on_ruling,
    "support": _on_backing,
    "evidence": _on_backing,
}
