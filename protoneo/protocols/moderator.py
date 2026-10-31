"""Moderator turns for ``moderated_debate`` (architecture §7.1, §7.2).

With ``params.moderator`` set, each debate round takes two steps. First the
moderator gets a ``moderate`` turn whose agenda lists the rule-based proposals
(``debate_agendas``), labeled with the panelists they are proposed for. The
moderator answers with a ``note`` whose ``ext.agenda`` is a list of
``{"participant", "kind", "ref", "note"}`` objects: ``participant`` is a
label from the moderator's view (``Panelist B``) or a participant ID, ``kind``
is ``event`` or ``criterion`` and ``ref`` an event ID or criterion ID.

On the next call the protocol reads that note. Every entry must name a
respond-capable participant and an existing event or criterion, and the
speakers must fit ``max_speakers``. One bad entry rejects the whole agenda,
because a partial agenda would silently drop what the moderator meant. A
rejected or missing agenda falls back to the rule-based one. Either way every
request of the respond step records where its agenda came from in
``TurnRequest.rationale``, so the step plan shows the fallback and its reason.

The protocol stays pure: it only reads the committed note. The moderator LLM
runs as an ordinary participant turn.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from protoneo.core.errors import ValidationFailed
from protoneo.ledger.types import LedgerEvent
from protoneo.ledger.views import LedgerView
from protoneo.protocols.base import AgendaItem, TurnKind, TurnRequest, Visibility
from protoneo.protocols.state import RunState, StepSummary

__all__ = [
    "MODERATE_INSTRUCTIONS",
    "AgendaReading",
    "moderate_request",
    "read_agenda",
    "resolve_moderator",
]

MODERATE_INSTRUCTIONS = (
    "You moderate the next debate round. Your agenda lists the open items and disputed "
    "criteria, each with the panelists it is proposed for. Emit one note. Put in ext.agenda "
    "the items each panelist must address next, as objects with participant (a panelist "
    "label), kind (event or criterion), ref (an event ID such as e3 or a criterion ID) and "
    "note (why). Leave out items that are settled or repetitive. Say in the note text why "
    "you chose this agenda."
)

_KINDS = ("event", "criterion")


def resolve_moderator(state: RunState, participant_id: str) -> str:
    if "moderate" not in state.spec.participant(participant_id).capabilities:
        raise ValidationFailed(f"participant {participant_id!r} lacks the moderate capability")
    return participant_id


def _view(state: RunState, moderator: str, visibility: Visibility) -> LedgerView:
    return LedgerView.build(
        state.ledger, viewer_id=moderator, visibility=visibility,
        participants=state.spec.participants, seed=state.spec.seed,
    )  # fmt: skip


def moderate_request(
    state: RunState,
    name: str,
    moderator: str,
    proposals: dict[str, list[AgendaItem]],
    *,
    round: int,
) -> TurnRequest:
    """The ``moderate`` request; its agenda merges ``proposals`` per item with panel labels."""
    view = _view(state, moderator, "open")
    merged: dict[tuple[str, str], list[str]] = {}
    for pid, items in proposals.items():
        for item in items:
            merged.setdefault((item.kind, item.ref), []).append(view.label_for(pid))
    agenda = [
        AgendaItem(kind=kind, ref=ref, note="proposed for " + ", ".join(labels))  # type: ignore[arg-type]
        for (kind, ref), labels in merged.items()
    ]
    return state.request(
        name, moderator, TurnKind.MODERATE, phase="moderate", round=round,
        visibility="open", agenda=agenda, instructions=MODERATE_INSTRUCTIONS,
    )  # fmt: skip


@dataclass(frozen=True)
class AgendaReading:
    """The respond agendas for the round, ``None`` when rejected, and where they came from."""

    agendas: dict[str, list[AgendaItem]] | None
    rationale: str


def _agenda_note(state: RunState, moderator: str, step: StepSummary) -> LedgerEvent | None:
    found = None
    for ev in state.ledger.events:
        if (
            ev.seq > step.as_of_seq
            and ev.speaker == moderator
            and ev.kind == "note"
            and "agenda" in ev.ext
            and state.ledger.is_valid(ev.event_id)
        ):
            found = ev
    return found


def _entry(
    raw: Any, view: LedgerView, state: RunState, responders: set[str]
) -> tuple[str, AgendaItem] | str:
    """``(participant_id, item)`` for one valid entry, or the reason it is invalid."""
    if not isinstance(raw, dict):
        return f"entry {raw!r} is not an object"
    who, kind, ref, note = (raw.get(k) for k in ("participant", "kind", "ref", "note"))
    pid = view.resolve_participant(who) if isinstance(who, str) else None
    if pid is None or pid not in responders:
        return f"participant {who!r} is not a respond-capable panelist"
    if kind not in _KINDS or not isinstance(ref, str):
        return f"entry for {who!r} needs kind event or criterion and a string ref"
    if kind == "event" and ref not in state.ledger:
        return f"event {ref!r} does not exist"
    if kind == "criterion" and ref not in {c.criterion_id for c in state.spec.criteria}:
        return f"criterion {ref!r} does not exist"
    text = note if isinstance(note, str) else ""
    return pid, AgendaItem(kind=kind, ref=ref, note=text)


def read_agenda(
    state: RunState,
    moderator: str,
    step: StepSummary,
    responders: set[str],
    max_speakers: int | None,
) -> AgendaReading:
    """The moderator's agenda from ``step``, or ``None`` agendas and why it was rejected."""
    note = _agenda_note(state, moderator, step)
    if note is None:
        return AgendaReading(None, "no moderator note with ext.agenda")
    raw = note.ext["agenda"]
    if not isinstance(raw, list) or not raw:
        return AgendaReading(None, f"moderator agenda in {note.event_id} is empty or not a list")
    view = _view(state, moderator, "open")
    agendas: dict[str, list[AgendaItem]] = {}
    for entry in raw:
        result = _entry(entry, view, state, responders)
        if isinstance(result, str):
            return AgendaReading(None, f"moderator agenda in {note.event_id} rejected: {result}")
        pid, item = result
        agendas.setdefault(pid, []).append(item)
    if max_speakers is not None and len(agendas) > max_speakers:
        return AgendaReading(
            None,
            f"moderator agenda in {note.event_id} rejected: {len(agendas)} speakers "
            f"exceed max_speakers {max_speakers}",
        )
    rationale = f"agenda from moderator note {note.event_id}"
    return AgendaReading(dict(sorted(agendas.items())), rationale)
