"""What one participant may see of the ledger (architecture §6.4).

A ``LedgerView`` is the ledger at a step's ``as_of_seq`` as seen by one viewer:

- ``blind``: the viewer's own events only.
- ``anonymized``: every event. Other speakers become ``Panelist A..Z`` (then
  ``AA``, ``AB`` ...). The order is a seeded shuffle, stable per
  ``(seed, viewer_id)``. It does not depend on the run ID, so a run replays
  from its seed with the same prompts. Roles and models are hidden.
- ``open``: every event, with speaker roles. Models are always hidden.

The viewer's own events show as ``You`` and the reserved speaker ``system``
stays ``system``. Participant IDs never appear in rendered text, so the
executor maps labels back with ``resolve_participant`` when it interprets
output. The guarantee covers what the view renders from event metadata. Free
text is shown as spoken.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from typing import Literal

from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.errors import NotFound
from protoneo.core.spec import Citation, Criterion, ParticipantSpec
from protoneo.ledger.distribution import render_distribution
from protoneo.ledger.reducer import reduce
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import ITEM_KINDS, LedgerEvent

__all__ = [
    "CHAIR_LABEL",
    "SELF_LABEL",
    "SYSTEM_SPEAKER",
    "LedgerView",
    "Visibility",
    "panelist_label",
    "state_as_of",
]

Visibility = Literal["blind", "anonymized", "open"]

SELF_LABEL = "You"
CHAIR_LABEL = "Chair"
SYSTEM_SPEAKER = "system"
_PREFIX = "Panelist "
_QUOTE_CHARS = 120
_VERIFICATION_TAGS = {
    "verified": "verified",
    "partially_verified": "partly verified",
    "unverified": "UNVERIFIED",
    "uncited": "uncited",
}


def panelist_label(index: int) -> str:
    """``Panelist A`` for 0, ``Panelist Z`` for 25, ``Panelist AA`` for 26, and so on."""
    letters = ""
    n = index + 1
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return _PREFIX + letters


def state_as_of(state: LedgerState, as_of_seq: int | None) -> LedgerState:
    """The state holding only events with ``seq <= as_of_seq`` (all when ``None``)."""
    if as_of_seq is None or as_of_seq >= state.seq:
        return state
    prefix = [e for e in state.events if e.seq <= as_of_seq]
    return reduce(prefix, adjudicators=state.adjudicators)


def _assign_labels(
    others: list[str], extra: list[str], *, viewer_id: str, seed: int
) -> dict[str, str]:
    """Seeded shuffle of the panel, then speakers outside the panel in ID order."""
    digest = sha256_hex(canonical_json(["ledger-view", seed, viewer_id]))
    order = sorted(others)
    random.Random(int(digest[:16], 16)).shuffle(order)
    order += sorted(extra)
    return {pid: panelist_label(i) for i, pid in enumerate(order)}


class LedgerView:
    """An immutable, labeled window onto a ``LedgerState``. Build with ``LedgerView.build``."""

    __slots__ = (
        "_events", "_labels", "_participants", "_reverse", "_visible", "state",
        "viewer_id", "visibility",
    )  # fmt: skip

    def __init__(
        self,
        state: LedgerState,
        *,
        viewer_id: str,
        visibility: Visibility,
        labels: dict[str, str],
        participants: dict[str, ParticipantSpec],
    ) -> None:
        self.state = state
        self.viewer_id = viewer_id
        self.visibility: Visibility = visibility
        self._labels = labels
        self._participants = participants
        self._events = tuple(
            e for e in state.events if visibility != "blind" or e.speaker == viewer_id
        )
        self._visible = frozenset(e.event_id for e in self._events)
        self._reverse = {label: pid for pid, label in labels.items()}

    @classmethod
    def build(
        cls,
        state: LedgerState,
        *,
        viewer_id: str,
        visibility: Visibility,
        participants: Sequence[ParticipantSpec],
        seed: int,
        as_of_seq: int | None = None,
    ) -> LedgerView:
        """The view of ``state`` truncated to ``as_of_seq`` for ``viewer_id``."""
        if visibility not in ("blind", "anonymized", "open"):
            raise ValueError(f"unknown visibility {visibility!r}")
        snapshot = state_as_of(state, as_of_seq)
        panel = {p.participant_id: p for p in participants}
        # A chair keeps one plain label instead of an anonymous one, and leaves the panel's
        # shuffle untouched: panelists answer the chair, not a peer of unknown standing.
        chairs = [
            pid for pid, p in panel.items()
            if p.kind == "human" and "moderate" in p.capabilities and pid != viewer_id
        ]  # fmt: skip
        others = [pid for pid in panel if pid != viewer_id and pid not in chairs]
        # Speakers outside the panel get labels from the full state, so a label
        # does not change as the view moves forward.
        known = set(panel) | {viewer_id, SYSTEM_SPEAKER}
        extra = {e.speaker for e in state.events if e.speaker not in known}
        extra |= {p for e in state.events for p in e.addressed_to if p not in known}
        labels = _assign_labels(
            others, sorted(extra), viewer_id=viewer_id, seed=seed
        )
        labels.update(
            {p: CHAIR_LABEL if i == 0 else f"{CHAIR_LABEL} {i + 1}" for i, p in enumerate(chairs)}
        )
        labels[viewer_id] = SELF_LABEL
        return cls(
            snapshot, viewer_id=viewer_id, visibility=visibility, labels=labels,
            participants=panel,
        )  # fmt: skip

    # Access

    @property
    def seq(self) -> int:
        """Sequence number of the last event in the underlying as-of state."""
        return self.state.seq

    @property
    def events(self) -> tuple[LedgerEvent, ...]:
        """The events this viewer may see, in sequence order."""
        return self._events

    def is_visible(self, event_id: str) -> bool:
        return event_id in self._visible

    def event(self, event_id: str) -> LedgerEvent:
        if event_id not in self._visible:
            raise NotFound(f"ledger event {event_id!r} is not visible in this view")
        return self.state.event(event_id)

    # Labels

    @property
    def label_to_participant(self) -> dict[str, str]:
        """Canonical label to participant ID, ``You`` included."""
        return dict(self._reverse)

    def label_for(self, participant_id: str) -> str:
        if participant_id == SYSTEM_SPEAKER:
            return SYSTEM_SPEAKER
        label = self._labels.get(participant_id)
        if label is None:
            raise NotFound(f"participant {participant_id!r} has no label in this view")
        return label

    def resolve_participant(self, label_or_id: str) -> str | None:
        """Participant ID for a label (``Panelist A``, ``panelist a``, ``A``, ``You``) or an ID."""
        text = " ".join(label_or_id.split())
        folded = text.casefold()
        for label, pid in self._reverse.items():
            short = label.removeprefix(_PREFIX)
            if folded in (label.casefold(), short.casefold()):
                return pid
        if text in self._labels:
            return text
        return None

    def _speaker(self, participant_id: str) -> str:
        label = self.label_for(participant_id)
        spec = self._participants.get(participant_id)
        if self.visibility == "open" and spec is not None and label not in (SELF_LABEL, spec.role):
            return f"{label} ({spec.role})"
        return label

    def _label_or_unknown(self, participant_id: str) -> str:
        try:
            return self.label_for(participant_id)
        except NotFound:
            return "unknown participant"

    # Rendering

    def render(self, criteria: Sequence[Criterion] = ()) -> str:
        """One compact line per visible event, for prompts."""
        if not self._events:
            return "(no events)"
        scales = {c.criterion_id: c for c in criteria}
        return "\n".join(self.render_event(e, scales) for e in self._events)

    def render_open_items(
        self, criteria: Sequence[Criterion] = (), *, viewer_id: str | None = None
    ) -> str:
        """Open, visible challenges, questions and corrections addressed to the viewer."""
        who = self.viewer_id if viewer_id is None else viewer_id
        items = [e for e in self.state.open_items(who) if e.event_id in self._visible]
        if not items:
            return "(nothing open is addressed to you)"
        scales = {c.criterion_id: c for c in criteria}
        return "\n".join(self.render_event(e, scales) for e in items)

    def render_distribution(self, criteria: Sequence[Criterion]) -> str:
        """The anonymized stance distribution per criterion with the other speakers' reasons.

        It carries no speaker labels, so a ``blind`` viewer may see it (``delphi``).
        """
        return render_distribution(self.state, criteria, viewer_id=self.viewer_id)

    def render_event(self, ev: LedgerEvent, criteria: dict[str, Criterion]) -> str:
        fields = [ev.event_id, self._speaker(ev.speaker), self._kind_field(ev, criteria)]
        tag = _VERIFICATION_TAGS.get(ev.verification)
        if tag:
            fields.append(tag)
        fields.append(self._status(ev))
        if ev.targets:
            fields.append("re " + ",".join(ev.targets))
        if ev.addressed_to:
            fields.append("to " + ",".join(self._label_or_unknown(p) for p in ev.addressed_to))
        if ev.tags:
            fields.append(" ".join("#" + t for t in ev.tags))
        if ev.text:
            fields.append(_one_line(ev.text))
        if ev.citations:
            fields.append("cites " + "; ".join(_citation(c) for c in ev.citations))
        return " | ".join(fields)

    def _kind_field(self, ev: LedgerEvent, criteria: dict[str, Criterion]) -> str:
        out: str = ev.kind
        if ev.criterion_id is not None:
            out += f" {ev.criterion_id}"
            if ev.value is not None:
                out += f"={_value(ev, criteria.get(ev.criterion_id))}"
        elif ev.value is not None:
            out += f" ={ev.value}"
        if ev.confidence is not None:
            out += f" conf {ev.confidence:.2f}"
        if ev.kind == "ruling" and ev.ext.get("outcome"):
            out += f" {ev.ext['outcome']}"
        return out

    def _status(self, ev: LedgerEvent) -> str:
        cause = self.state.invalidated_by(ev.event_id)
        status = "valid" if cause is None else f"invalid by {cause.event_id}"
        if ev.kind in ITEM_KINDS:
            status += ", open" if self.state.is_open(ev.event_id) else ", closed"
        return status


def _value(ev: LedgerEvent, criterion: Criterion | None) -> str:
    assert ev.value is not None
    label = criterion.scale.label_for(ev.value) if criterion is not None else None
    return f"{ev.value} ({label})" if label and label != str(ev.value) else str(ev.value)


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _citation(c: Citation) -> str:
    ref = c.span_id or c.event_id or "?"
    if not c.quote:
        return ref
    quote = _one_line(c.quote)
    if len(quote) > _QUOTE_CHARS:
        quote = quote[: _QUOTE_CHARS - 1] + "…"
    return f'{ref} "{quote}"'
