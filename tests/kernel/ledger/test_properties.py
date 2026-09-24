"""reduce equals a fold of apply, and a prefix never sees later events (§6.3)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from protoneo.ledger.reducer import apply, reduce
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent

T0 = datetime(2026, 1, 1, tzinfo=UTC)
SPEAKERS = ("a", "b", "c", "j")
JUDGES = frozenset({"j"})
CRITERIA = ("q1", "q2")
KINDS = (
    "claim", "claim", "evidence", "support", "challenge", "question", "answer",
    "concession", "retract", "correction", "stance", "stance", "ruling", "note",
)  # fmt: skip


def _candidates(kind: str, speaker: str, prior: list[LedgerEvent]) -> list[str]:
    """Targets that the kernel's draft validation (§8.6) would accept."""
    own = {e.event_id for e in prior if e.speaker == speaker}
    if kind == "retract":
        return sorted(own)
    if kind == "concession":
        return [
            e.event_id for e in prior
            if e.kind in ("challenge", "correction") and own & set(e.targets)
        ]  # fmt: skip
    if kind == "answer":
        return [e.event_id for e in prior if e.kind in ("question", "challenge", "correction")]
    if kind in ("evidence", "support", "challenge", "correction"):
        return [e.event_id for e in prior if e.kind == "claim"]
    if kind in ("ruling", "stance"):
        return [e.event_id for e in prior]
    return []


@st.composite
def ledgers(draw: st.DrawFn) -> list[LedgerEvent]:
    events: list[LedgerEvent] = []
    for seq in range(1, draw(st.integers(0, 30)) + 1):
        kind = draw(st.sampled_from(KINDS))
        speaker = draw(st.sampled_from(SPEAKERS))
        options = _candidates(kind, speaker, events)
        if kind in ("retract", "concession", "answer", "evidence", "support", "correction"):
            if not options:
                kind, options = "note", []
        targets = (
            draw(st.lists(st.sampled_from(options), max_size=2, unique=True)) if options else []
        )
        extra: dict[str, Any] = {}
        if kind == "stance":
            extra = {
                "criterion_id": draw(st.sampled_from(CRITERIA)),
                "value": draw(st.integers(1, 3)),
            }
        elif kind == "ruling":
            extra = {
                "ext": {"outcome": draw(st.sampled_from(["upheld", "overturned", "unresolved"]))}
            }
        elif kind in ("challenge", "question", "correction"):
            extra = {
                "addressed_to": draw(st.lists(st.sampled_from(SPEAKERS), max_size=2, unique=True))
            }
        events.append(
            LedgerEvent(
                run_id="r1",
                seq=seq,
                event_id=f"e{seq}",
                local_id="x",
                kind=kind,
                speaker=speaker,
                targets=targets,
                created_at=T0,
                tags=draw(st.lists(st.sampled_from(["s", "w"]), max_size=1)),
                verification=draw(st.sampled_from(["verified", "unverified", "not_applicable"])),
                **extra,
            )
        )
    return events


def _observe(state: LedgerState) -> dict[str, Any]:
    """Everything the public query surface reports, as plain event IDs."""
    ids = [e.event_id for e in state.events]

    def some(e: LedgerEvent | None) -> str | None:
        return e.event_id if e else None

    return {
        "seq": state.seq,
        "valid": {i: state.is_valid(i) for i in ids},
        "trusted": {i: state.is_trusted(i) for i in ids},
        "open": {i: state.is_open(i) for i in ids},
        "replacement": {i: some(state.replacement(i)) for i in ids},
        "cause": {i: some(state.invalidated_by(i)) for i in ids},
        "inbox": {p: [e.event_id for e in state.open_items(p)] for p in SPEAKERS},
        "current": {
            c: {p: e.event_id for p, e in state.current_stances(c).items()} for c in CRITERIA
        },
        "changes": [(c.previous.event_id, c.current.event_id) for c in state.stance_changes()],
        "claims": [e.event_id for e in state.valid_claims()],
        "trusted_claims": [e.event_id for e in state.valid_claims(tags={"s"}, trusted_only=True)],
    }


def _mentioned(observed: dict[str, Any]) -> set[int]:
    text = repr(observed)
    found: set[int] = set()
    for chunk in text.split("'e")[1:]:
        digits = chunk.split("'", 1)[0]
        if digits.isdigit():
            found.add(int(digits))
    return found


@settings(max_examples=150, deadline=None)
@given(ledgers())
def test_reduce_equals_fold_and_prefixes_are_closed(events: list[LedgerEvent]) -> None:
    state = LedgerState(adjudicators=JUDGES)
    snapshots = [state]
    for e in events:
        state = apply(state, e)
        snapshots.append(state)

    full = reduce(events, adjudicators=JUDGES)
    assert full == state
    assert _observe(full) == _observe(state)

    # Every snapshot is still what reducing its prefix gives, after later applies,
    # and nothing it reports refers to an event past its prefix.
    for k, snap in enumerate(snapshots):
        prefix = reduce(events[:k], adjudicators=JUDGES)
        assert prefix == snap
        assert prefix.events == tuple(events[:k])
        observed = _observe(prefix)
        assert observed == _observe(snap)
        assert all(n <= k for n in _mentioned(observed))
