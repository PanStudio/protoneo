"""Crux detection over current stances and open items (architecture §6.3)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from protoneo.core.scale import Scale, ScaleValue
from protoneo.core.spec import Criterion, DecisionRule
from protoneo.ledger.cruxes import Crux, find_cruxes
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "not_applicable")
    return LedgerEvent(
        run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


def crit(scale: Scale, rule: DecisionRule = "none") -> Criterion:
    return Criterion(criterion_id="q", title="Q", scale=scale, decision_rule=rule)


def stances(*values: tuple[str, ScaleValue]) -> list[LedgerEvent]:
    return [ev(i, "stance", who, criterion_id="q", value=v) for i, (who, v) in enumerate(values, 1)]


FIVE = Scale(kind="numeric", min=1, max=5, step=1)  # spread of 1 point = 0.25


@pytest.mark.parametrize(
    ("values", "threshold", "is_crux"),
    [
        ([2, 3], 0.25, True),  # spread exactly at the threshold
        ([2, 3], 0.2500001, False),
        ([3, 3], 0.0, True),
        ([1, 3, 2], 0.5, True),
        ([1, 3, 2], 0.51, False),
    ],
)
def test_numeric_spread_at_threshold_boundary(
    values: list[int], threshold: float, is_crux: bool
) -> None:
    state = reduce(stances(*[(f"p{i}", v) for i, v in enumerate(values)]))
    found = find_cruxes(state, [crit(FIVE)], threshold)
    assert bool(found) is is_crux


def test_numeric_crux_fields_and_deterministic_extremes() -> None:
    # p2 revises from 1 to 5, so current stances are p0=2, p1=2, p2=5, p3=5.
    events = stances(("p3", 5), ("p1", 2), ("p2", 1), ("p0", 2))
    events.append(ev(5, "stance", "p2", criterion_id="q", value=5))
    [crux] = find_cruxes(reduce(events), [crit(FIVE)])
    assert crux == Crux(
        kind="criterion", criterion_id="q", spread=0.75,
        values={"p0": 2, "p1": 2, "p2": 5, "p3": 5}, extremes=["p0", "p2"],
    )  # fmt: skip


def test_ordinal_labels_and_retracted_stances() -> None:
    scale = Scale(kind="ordinal", labels=["reject", "weak", "accept"])
    events = stances(("a", "reject"), ("b", "accept"))
    assert find_cruxes(reduce(events), [crit(scale)])[0].spread == 1.0
    events.append(ev(3, "retract", "b", "e2"))
    assert find_cruxes(reduce(events), [crit(scale)]) == []  # one current stance left


def test_categorical_split_and_agreement() -> None:
    scale = Scale(kind="categorical", options=["x", "y", "z"])
    split = reduce(stances(("a", "y"), ("b", "x"), ("c", "y"), ("d", "z")))
    [crux] = find_cruxes(split, [crit(scale, "majority")], threshold=0.99)
    assert crux.spread == 0.5 and crux.extremes == ["a", "b"]
    agree = reduce(stances(("a", "y"), ("b", "y")))
    assert find_cruxes(agree, [crit(scale, "majority")], threshold=0.0) == []


def test_boolean_disagreement_and_text_never() -> None:
    split = reduce(stances(("a", True), ("b", False)))
    [crux] = find_cruxes(split, [crit(Scale(kind="boolean"))])
    assert crux.extremes == ["b", "a"] and crux.spread == 0.5  # tie: False comes first
    words = reduce(stances(("a", "good"), ("b", "bad")))
    assert find_cruxes(words, [crit(Scale(kind="text"))], threshold=0.0) == []


def test_claim_with_open_challenge_is_a_crux_until_closed() -> None:
    events = [
        ev(1, "claim", "a"),
        ev(2, "challenge", "b", "e1"),
        ev(3, "correction", "c", "e1"),
        ev(4, "claim", "a"),
        ev(5, "question", "b", "e4"),
    ]
    state = reduce(events)
    assert find_cruxes(state, []) == [Crux(kind="claim", event_id="e1", open_items=["e2", "e3"])]
    assert state.cruxes([]) == find_cruxes(state, [])
    answered = reduce([*events, ev(6, "answer", "a", "e2")])
    assert find_cruxes(answered, [])[0].open_items == ["e3"]
    closed = reduce([*events, ev(6, "answer", "a", "e2"), ev(7, "answer", "a", "e3")])
    assert find_cruxes(closed, []) == []
    retracted = reduce([*events, ev(6, "retract", "a", "e1")])
    assert find_cruxes(retracted, []) == []
