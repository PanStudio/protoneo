"""Ledger validity, open items, trust and stances (architecture §6.2, §6.3)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from protoneo.core.errors import Conflict
from protoneo.ledger.reducer import apply, reduce
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent

T0 = datetime(2026, 1, 1, tzinfo=UTC)
JUDGES = frozenset({"j"})


def ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "not_applicable")
    return LedgerEvent(
        run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


CLAIM = ev(1, "claim", "a")
OVERTURN = {"ext": {"outcome": "overturned"}}

# (name, events after CLAIM, is e1 valid, replacement of e1)
VALIDITY_CASES: list[tuple[str, list[LedgerEvent], bool, str | None]] = [
    ("claim alone", [], True, None),
    ("rule 1: retract by speaker", [ev(2, "retract", "a", "e1")], False, None),
    ("retract by non-speaker is ignored", [ev(2, "retract", "b", "e1")], True, None),
    ("challenge alone", [ev(2, "challenge", "b", "e1")], True, None),
    ("answered challenge", [ev(2, "challenge", "b", "e1"), ev(3, "answer", "a", "e2")], True, None),
    (
        "rule 2: conceded challenge",
        [ev(2, "challenge", "b", "e1"), ev(3, "concession", "a", "e2")],
        False,
        None,
    ),
    (
        "concession by the challenger does not invalidate",
        [ev(2, "challenge", "b", "e1"), ev(3, "concession", "b", "e2")],
        True,
        None,
    ),
    ("correction alone", [ev(2, "correction", "b", "e1")], True, None),
    (
        "rule 2: conceded correction replaces the claim",
        [ev(2, "correction", "b", "e1"), ev(3, "concession", "a", "e2")],
        False,
        "e2",
    ),
    ("rule 3: adjudicator overturns", [ev(2, "ruling", "j", "e1", **OVERTURN)], False, None),
    ("overturn by non-adjudicator", [ev(2, "ruling", "b", "e1", **OVERTURN)], True, None),
    (
        "adjudicator upholds",
        [ev(2, "ruling", "j", "e1", ext={"outcome": "upheld"})],
        True,
        None,
    ),
    ("support by another", [ev(2, "support", "b", "e1")], True, None),
    (
        "retracting the retract does not restore",
        [ev(2, "retract", "a", "e1"), ev(3, "retract", "a", "e2")],
        False,
        None,
    ),
]


@pytest.mark.parametrize(
    ("later", "valid", "replacement"),
    [c[1:] for c in VALIDITY_CASES],
    ids=[c[0] for c in VALIDITY_CASES],
)
def test_validity_rules(later: list[LedgerEvent], valid: bool, replacement: str | None) -> None:
    events = [CLAIM, *later]
    state = reduce(events, adjudicators=JUDGES)
    assert state.is_valid("e1") is valid
    found = state.replacement("e1")
    assert (found.event_id if found else None) == replacement
    # Validity at seq N only sees events up to N.
    assert reduce(events[:1], adjudicators=JUDGES).is_valid("e1")


# (name, events after CLAIM, is e2 open for participant a)
OPEN_CASES: list[tuple[str, list[LedgerEvent], bool]] = [
    ("challenge is open", [ev(2, "challenge", "b", "e1", addressed_to=["a"])], True),
    (
        "addressee answers",
        [ev(2, "challenge", "b", "e1", addressed_to=["a"]), ev(3, "answer", "a", "e2")],
        False,
    ),
    (
        "non-addressee answer leaves it open",
        [ev(2, "challenge", "b", "e1", addressed_to=["a"]), ev(3, "answer", "c", "e2")],
        True,
    ),
    (
        "addressee concedes",
        [ev(2, "challenge", "b", "e1", addressed_to=["a"]), ev(3, "concession", "a", "e2")],
        False,
    ),
    (
        "any ruling closes",
        [ev(2, "challenge", "b", "e1", addressed_to=["a"]), ev(3, "ruling", "c", "e2")],
        False,
    ),
    (
        "speaker retracts",
        [ev(2, "challenge", "b", "e1", addressed_to=["a"]), ev(3, "retract", "b", "e2")],
        False,
    ),
    ("addressees default to the target speaker", [ev(2, "challenge", "b", "e1")], True),
    ("correction is open", [ev(2, "correction", "b", "e1")], True),
    (
        "answered correction",
        [ev(2, "correction", "b", "e1"), ev(3, "answer", "a", "e2")],
        False,
    ),
    ("question to a", [ev(2, "question", "b", addressed_to=["a"])], True),
]


@pytest.mark.parametrize(
    ("later", "is_open"), [c[1:] for c in OPEN_CASES], ids=[c[0] for c in OPEN_CASES]
)
def test_open_items(later: list[LedgerEvent], is_open: bool) -> None:
    state = reduce([CLAIM, *later])
    assert state.is_open("e2") is is_open
    assert [e.event_id for e in state.open_items("a")] == (["e2"] if is_open else [])
    assert state.open_items("b") == []


def _unverified_claim() -> LedgerEvent:
    return ev(1, "claim", "a", verification="unverified")


VERIFIED = {"verification": "verified"}

# (name, events, is e1 trusted)
TRUST_CASES: list[tuple[str, list[LedgerEvent], bool]] = [
    ("verified claim", [ev(1, "claim", "a", **VERIFIED)], True),
    ("unverified claim", [_unverified_claim()], False),
    (
        "verified support by another",
        [_unverified_claim(), ev(2, "support", "b", "e1", **VERIFIED)],
        True,
    ),
    (
        "verified evidence by another",
        [_unverified_claim(), ev(2, "evidence", "b", "e1", **VERIFIED)],
        True,
    ),
    (
        "verified support by self",
        [_unverified_claim(), ev(2, "support", "a", "e1", **VERIFIED)],
        False,
    ),
    (
        "unverified support by another",
        [_unverified_claim(), ev(2, "support", "b", "e1", verification="unverified")],
        False,
    ),
    (
        "retracted support",
        [_unverified_claim(), ev(2, "support", "b", "e1", **VERIFIED), ev(3, "retract", "b", "e2")],
        False,
    ),
    (
        "verified but retracted",
        [ev(1, "claim", "a", **VERIFIED), ev(2, "retract", "a", "e1")],
        False,
    ),
]


@pytest.mark.parametrize(
    ("events", "trusted"), [c[1:] for c in TRUST_CASES], ids=[c[0] for c in TRUST_CASES]
)
def test_trust(events: list[LedgerEvent], trusted: bool) -> None:
    assert reduce(events).is_trusted("e1") is trusted


def test_stances_history_current_and_changes() -> None:
    events = [
        ev(1, "stance", "a", criterion_id="q", value=3),
        ev(2, "stance", "b", criterion_id="q", value=1),
        ev(3, "stance", "a", criterion_id="q", value=4),
        ev(4, "stance", "a", criterion_id="q", value=4),
        ev(5, "stance", "a", criterion_id="other", value=2),
        ev(6, "retract", "a", "e4"),
    ]
    state = reduce(events)
    assert [e.event_id for e in state.stance_history("a", "q")] == ["e1", "e3", "e4"]
    assert state.current_stance("a", "q") == events[2]  # e4 retracted, e3 is current
    assert state.current_stance("c", "q") is None
    assert {p: e.event_id for p, e in state.current_stances("q").items()} == {"a": "e3", "b": "e2"}
    changes = [(c.previous.event_id, c.current.event_id) for c in state.stance_changes()]
    assert changes == [("e1", "e3")]


def test_current_stances_follow_apply_after_a_read() -> None:
    """Reading a snapshot's stances must not hide a later speaker from the next snapshot."""
    base = reduce([ev(1, "stance", "b", criterion_id="q", value=1)])
    assert list(base.current_stances("q")) == ["b"]
    later = apply(base, ev(2, "stance", "a", criterion_id="q", value=3))
    assert list(later.current_stances("q")) == ["a", "b"]
    assert list(base.current_stances("q")) == ["b"]
    assert later.current_stances("none") == {}


def test_valid_claims_filters_and_replacements() -> None:
    events = [
        ev(1, "claim", "a", tags=["weak"], verification="unverified"),
        ev(2, "claim", "a", tags=["strong"], verification="verified"),
        ev(3, "correction", "b", "e1", verification="verified"),
        ev(4, "concession", "a", "e3"),
        ev(5, "claim", "b", verification="unverified"),
    ]
    state = reduce(events)
    assert [e.event_id for e in state.valid_claims()] == ["e2", "e3", "e5"]
    assert [e.event_id for e in state.valid_claims(tags={"weak"})] == ["e3"]
    assert [e.event_id for e in state.valid_claims(trusted_only=True)] == ["e2", "e3"]


def test_apply_on_an_old_state_branches_without_disturbing_the_tip() -> None:
    base = reduce([CLAIM])
    tip = apply(base, ev(2, "retract", "a", "e1"))
    branch = apply(base, ev(2, "support", "b", "e1"))
    assert not tip.is_valid("e1") and tip.event("e2").kind == "retract"
    assert branch.is_valid("e1") and branch.event("e2").kind == "support"
    assert base.events == (CLAIM,) and base.seq == 1
    assert LedgerState() == reduce([])


def test_out_of_order_or_duplicate_events_conflict() -> None:
    state = reduce([CLAIM, ev(2, "note", "a")])
    with pytest.raises(Conflict):
        apply(state, ev(2, "note", "a"))
    with pytest.raises(Conflict):
        reduce([ev(2, "note", "a"), CLAIM])
