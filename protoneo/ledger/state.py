"""LedgerState: an immutable snapshot of the argument ledger (architecture §6.3).

Validity, trust, open status and current stances are derived from the events
alone, as defined in §6.2. The derived tables are persistent maps: each map is
a fixed tuple of hash buckets, and a writer copies only the buckets it touches,
so ``apply`` costs the size of one bucket instead of the size of the ledger.
The event log is an append-only list shared between a state and the states
derived from it; each state reads only its own prefix of that list.

Crux detection lives in ``protoneo.ledger.cruxes``; ``cruxes`` delegates to it.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple

from protoneo.core.errors import NotFound
from protoneo.ledger.types import ITEM_KINDS, TRUSTED_VERIFICATIONS, LedgerEvent

if TYPE_CHECKING:
    from protoneo.core.spec import Criterion
    from protoneo.ledger.cruxes import Crux

__all__ = ["LedgerState", "StanceChange"]

_WIDTH = 256
_MASK = _WIDTH - 1
_EMPTY: dict[Any, Any] = {}


class PMap[K, V]:
    """A persistent hash map. Readers only; build or change one through ``Transient``."""

    __slots__ = ("_buckets",)

    def __init__(self, buckets: tuple[dict[K, V], ...] | None = None) -> None:
        self._buckets: tuple[dict[K, V], ...] = buckets or (_EMPTY,) * _WIDTH

    def get(self, key: K) -> V | None:
        return self._buckets[hash(key) & _MASK].get(key)

    def __contains__(self, key: object) -> bool:
        return key in self._buckets[hash(key) & _MASK]

    def items(self) -> Iterator[tuple[K, V]]:
        for bucket in self._buckets:
            yield from bucket.items()

    def __len__(self) -> int:
        return sum(len(b) for b in self._buckets)

    def __eq__(self, other: object) -> bool:
        # Equal contents land in equal buckets, and dict equality ignores order.
        return isinstance(other, PMap) and self._buckets == other._buckets

    __hash__ = None  # type: ignore[assignment]


class Transient[K, V]:
    """A writer over a ``PMap`` that copies each bucket once, on its first write."""

    __slots__ = ("_buckets", "_owned")

    def __init__(self, source: PMap[K, V]) -> None:
        self._buckets: list[dict[K, V]] = list(source._buckets)
        self._owned: set[int] = set()

    def get(self, key: K) -> V | None:
        return self._buckets[hash(key) & _MASK].get(key)

    def __contains__(self, key: object) -> bool:
        return key in self._buckets[hash(key) & _MASK]

    def set(self, key: K, value: V) -> None:
        i = hash(key) & _MASK
        bucket = self._buckets[i]
        if i not in self._owned:
            bucket = dict(bucket)
            self._buckets[i] = bucket
            self._owned.add(i)
        bucket[key] = value

    def set_new(self, key: K, value: V) -> None:
        """Set ``key`` only if absent, so the first cause is kept."""
        if key not in self:
            self.set(key, value)

    def freeze(self) -> PMap[K, V]:
        return PMap(tuple(self._buckets))


def _append[K](t: Transient[K, tuple[str, ...]], key: K, event_id: str) -> None:
    t.set(key, (t.get(key) or ()) + (event_id,))


@dataclass(frozen=True, slots=True)
class Tables:
    """The derived indexes of one state. Keys and values are event IDs unless noted."""

    by_id: PMap[str, LedgerEvent]
    invalid: PMap[str, str]  # event -> first event that invalidated it (§6.2 rules 1-3)
    replacement: PMap[str, str]  # claim -> conceded correction that replaces it
    closed: PMap[str, str]  # challenge, question or correction -> first closing event
    stances: PMap[tuple[str, str], tuple[str, ...]]  # (speaker, criterion) -> stance history
    backers: PMap[str, tuple[str, ...]]  # event -> verified support/evidence from others
    inbox: PMap[str, tuple[str, ...]]  # participant -> items addressed to them

    @staticmethod
    def empty() -> Tables:
        e: PMap[Any, Any] = PMap()
        return Tables(e, e, e, e, e, e, e)


@dataclass(slots=True)
class TableWriter:
    """Transient writers over every table, used by the reducer for one or many events."""

    by_id: Transient[str, LedgerEvent]
    invalid: Transient[str, str]
    replacement: Transient[str, str]
    closed: Transient[str, str]
    stances: Transient[tuple[str, str], tuple[str, ...]]
    backers: Transient[str, tuple[str, ...]]
    inbox: Transient[str, tuple[str, ...]]

    @staticmethod
    def over(t: Tables) -> TableWriter:
        return TableWriter(
            Transient(t.by_id), Transient(t.invalid), Transient(t.replacement),
            Transient(t.closed), Transient(t.stances), Transient(t.backers),
            Transient(t.inbox),
        )  # fmt: skip

    def append_stance(self, key: tuple[str, str], event_id: str) -> None:
        _append(self.stances, key, event_id)

    def append_backer(self, target_id: str, event_id: str) -> None:
        _append(self.backers, target_id, event_id)

    def append_inbox(self, participant_id: str, event_id: str) -> None:
        _append(self.inbox, participant_id, event_id)

    def freeze(self) -> Tables:
        return Tables(
            self.by_id.freeze(), self.invalid.freeze(), self.replacement.freeze(),
            self.closed.freeze(), self.stances.freeze(), self.backers.freeze(),
            self.inbox.freeze(),
        )  # fmt: skip


class StanceChange(NamedTuple):
    """Two consecutive stances by one speaker on one criterion with different values."""

    previous: LedgerEvent
    current: LedgerEvent


class LedgerState:
    """Immutable snapshot of a ledger. Build with ``reduce`` and extend with ``apply``.

    ``adjudicators`` names the participants holding the ``adjudicate``
    capability. Only their ``overturned`` rulings invalidate events (§6.2 rule 3).
    The reducer is pure over events, so the caller supplies this set from the
    run spec. It defaults to empty, in which case no ruling invalidates anything.
    """

    __slots__ = ("_adjudicators", "_count", "_events", "_log", "_speakers", "_tables")

    def __init__(self, *, adjudicators: Iterable[str] = ()) -> None:
        self._adjudicators = frozenset(adjudicators)
        self._log: list[LedgerEvent] = []
        self._count = 0
        self._tables = Tables.empty()
        self._events: tuple[LedgerEvent, ...] | None = ()
        self._speakers: dict[str, list[str]] | None = None

    @classmethod
    def _derive(cls, base: LedgerState, log: list[LedgerEvent], tables: Tables) -> LedgerState:
        state = cls.__new__(cls)
        state._adjudicators = base._adjudicators
        state._log = log
        state._count = len(log)
        state._tables = tables
        state._events = None
        state._speakers = None
        return state

    # Identity and access

    @property
    def seq(self) -> int:
        """Sequence number of the last event, or 0 for an empty ledger."""
        return self._log[self._count - 1].seq if self._count else 0

    @property
    def adjudicators(self) -> frozenset[str]:
        return self._adjudicators

    @property
    def events(self) -> tuple[LedgerEvent, ...]:
        """All events of this snapshot in sequence order."""
        if self._events is None:
            self._events = tuple(self._log[: self._count])
        return self._events

    def __len__(self) -> int:
        return self._count

    def __contains__(self, event_id: object) -> bool:
        return event_id in self._tables.by_id

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, LedgerState):
            return NotImplemented
        return (
            self._adjudicators == other._adjudicators
            and self._count == other._count
            and self._tables == other._tables
            and self.events == other.events
        )

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"LedgerState(seq={self.seq}, events={self._count})"

    def event(self, event_id: str) -> LedgerEvent:
        found = self._tables.by_id.get(event_id)
        if found is None:
            raise NotFound(f"ledger event {event_id!r} is not in this state")
        return found

    # Validity and trust (§6.2)

    def is_valid(self, event_id: str) -> bool:
        self.event(event_id)
        return event_id not in self._tables.invalid

    def invalidated_by(self, event_id: str) -> LedgerEvent | None:
        """The first retract, concession or ruling that invalidated the event, if any."""
        self.event(event_id)
        cause = self._tables.invalid.get(event_id)
        return None if cause is None else self.event(cause)

    def replacement(self, event_id: str) -> LedgerEvent | None:
        """The conceded correction that replaces this claim, if any (§6.2 rule 2)."""
        self.event(event_id)
        found = self._tables.replacement.get(event_id)
        return None if found is None else self.event(found)

    def is_trusted(self, event_id: str) -> bool:
        """Valid and verified on its own, or valid and backed by a verified other participant."""
        ev = self.event(event_id)
        if event_id in self._tables.invalid:
            return False
        if ev.verification in TRUSTED_VERIFICATIONS:
            return True
        backers = self._tables.backers.get(event_id) or ()
        return any(b not in self._tables.invalid for b in backers)

    # Stances

    def stance_history(self, participant_id: str, criterion_id: str) -> list[LedgerEvent]:
        """Every stance the participant took on the criterion, oldest first, retracted included."""
        ids = self._tables.stances.get((participant_id, criterion_id)) or ()
        return [self.event(i) for i in ids]

    def current_stance(self, participant_id: str, criterion_id: str) -> LedgerEvent | None:
        """The latest valid stance by the participant on the criterion."""
        ids = self._tables.stances.get((participant_id, criterion_id)) or ()
        for i in reversed(ids):
            if i not in self._tables.invalid:
                return self.event(i)
        return None

    def current_stances(self, criterion_id: str) -> dict[str, LedgerEvent]:
        """Current stance per participant on the criterion, ordered by participant ID."""
        out: dict[str, LedgerEvent] = {}
        for p in self._speakers_on().get(criterion_id, ()):
            current = self.current_stance(p, criterion_id)
            if current is not None:
                out[p] = current
        return out

    def stance_changes(self) -> Iterator[StanceChange]:
        """Consecutive stance pairs whose value differs, in order of the later stance.

        Pairs come from the full history as spoken, so a change counts even if
        either stance was later retracted.
        """
        changes: list[StanceChange] = []
        for key in self._stance_keys():
            history = self.stance_history(*key)
            for prev, cur in zip(history, history[1:], strict=False):
                if prev.value != cur.value:
                    changes.append(StanceChange(prev, cur))
        changes.sort(key=lambda c: c.current.seq)
        return iter(changes)

    def _stance_keys(self) -> list[tuple[str, str]]:
        return sorted(k for k, _ in self._tables.stances.items())

    def _speakers_on(self) -> dict[str, list[str]]:
        """Participant IDs with a stance on each criterion, sorted; built once per snapshot."""
        if self._speakers is None:
            speakers: dict[str, list[str]] = {}
            for p, c in self._stance_keys():
                speakers.setdefault(c, []).append(p)
            self._speakers = speakers
        return self._speakers

    def cruxes(self, criteria: Sequence[Criterion], threshold: float = 0.25) -> list[Crux]:
        """Criterion and claim cruxes; see ``protoneo.ledger.cruxes.find_cruxes``."""
        from protoneo.ledger.cruxes import find_cruxes  # cruxes imports this module

        return find_cruxes(self, criteria, threshold)

    # Open items

    def is_open(self, event_id: str) -> bool:
        """A valid challenge, question or correction that nothing has closed yet."""
        ev = self.event(event_id)
        return (
            ev.kind in ITEM_KINDS
            and event_id not in self._tables.closed
            and event_id not in self._tables.invalid
        )

    def open_items(self, addressed_to: str) -> list[LedgerEvent]:
        """Open challenges, questions and corrections addressed to the participant."""
        ids = self._tables.inbox.get(addressed_to) or ()
        return [self.event(i) for i in ids if self.is_open(i)]

    # Claims

    def valid_claims(
        self, *, tags: set[str] | None = None, trusted_only: bool = False
    ) -> list[LedgerEvent]:
        """Valid claims plus conceded corrections standing in for the claims they replace.

        ``tags`` keeps events sharing at least one tag. A replacement matches on
        its own tags and the tags of the claim it replaces.
        """
        replacing: dict[str, set[str]] = {}
        for claim_id, correction_id in self._tables.replacement.items():
            replacing.setdefault(correction_id, set()).update(self.event(claim_id).tags)
        out: list[LedgerEvent] = []
        for ev in self.events:
            if ev.kind != "claim" and ev.event_id not in replacing:
                continue
            if ev.event_id in self._tables.invalid:
                continue
            if tags is not None:
                own = set(ev.tags) | replacing.get(ev.event_id, set())
                if not own & tags:
                    continue
            if trusted_only and not self.is_trusted(ev.event_id):
                continue
            out.append(ev)
        return out
