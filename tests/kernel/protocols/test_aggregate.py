"""Kernel decisions by decision rule (architecture §7.3)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from protoneo.core.errors import ValidationFailed
from protoneo.core.spec import Criterion, ParticipantSpec
from protoneo.ledger.reducer import reduce
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.protocols.aggregate import aggregate_decisions, chair_decisions_from

T0 = datetime(2026, 1, 1, tzinfo=UTC)
NUM = {"kind": "ordinal", "min": 1, "max": 5, "step": 1}
LABELS = {"kind": "ordinal", "labels": ["low", "mid", "high"]}
CATS = {"kind": "categorical", "options": ["x", "y", "z"]}


def crit(rule: str, scale: dict[str, Any] = NUM) -> Criterion:
    return Criterion.model_validate(
        {"criterion_id": "c", "title": "C", "scale": scale, "decision_rule": rule}
    )


def ledger(*stances: tuple[Any, ...], extra: list[dict[str, Any]] | None = None) -> LedgerState:
    """Stances ``(speaker, value[, confidence])`` on criterion ``c``, then ``extra`` events."""
    events = []
    for i, s in enumerate(stances, start=1):
        conf = s[2] if len(s) == 3 else None
        events.append(
            LedgerEvent(
                run_id="r",
                seq=i,
                event_id=f"e{i}",
                local_id="s",
                kind="stance",
                speaker=s[0],
                criterion_id="c",
                value=s[1],
                confidence=conf,
                verification="not_applicable",
                created_at=T0,
            )
        )
    for j, kw in enumerate(extra or [], start=len(events) + 1):
        events.append(
            LedgerEvent(
                run_id="r",
                seq=j,
                event_id=f"e{j}",
                local_id="d",
                verification="not_applicable",
                created_at=T0,
                **kw,
            )
        )
    return reduce(events)


def one(state: LedgerState, criterion: Criterion, **kw: Any) -> Any:
    [draft] = aggregate_decisions(state, [criterion], **kw)
    assert draft.kind == "decision" and draft.criterion_id == "c"
    assert draft.ext["method"] == criterion.decision_rule
    return draft


@pytest.mark.parametrize(
    ("stances", "expected"),
    [
        ([("a", 1), ("b", 4), ("c", 5)], 4),
        ([("a", 2), ("b", 5)], 2),  # tie goes to the lower value
        ([("a", 5), ("b", 3), ("c", 2), ("d", 4)], 3),
    ],
)
def test_median(stances: list[tuple[str, int]], expected: int) -> None:
    d = one(ledger(*stances), crit("median"))
    assert d.value == expected
    assert d.ext["distribution"] == dict(stances)
    assert sorted(d.targets) == [f"e{i}" for i in range(1, len(stances) + 1)]


def test_median_on_labels_uses_level_order() -> None:
    d = one(
        ledger(("a", "high"), ("b", "low"), ("c", "mid"), ("d", "high")), crit("median", LABELS)
    )
    assert d.value == "mid"


def test_mean_is_confidence_weighted_and_on_step() -> None:
    d = one(ledger(("a", 1, 0.1), ("b", 5, 0.9)), crit("mean"))
    assert d.value == 5  # 1*0.1 + 5*0.9 = 4.6, rounds to the step
    assert one(ledger(("a", 1), ("b", 2)), crit("mean")).value == 2  # 1.5 rounds half up


def test_majority_winner_and_tie() -> None:
    assert one(ledger(("a", "x"), ("b", "y"), ("c", "x")), crit("majority", CATS)).value == "x"
    tied = one(ledger(("a", "z"), ("b", "x")), crit("majority", CATS))
    assert tied.value is None and tied.ext["tie"] == ["x", "z"]


def test_chair_takes_the_chair_decision() -> None:
    state = ledger(
        ("a", 1),
        ("b", 2),
        extra=[{"kind": "decision", "speaker": "s", "criterion_id": "c", "value": 4}],
    )
    chairs = chair_decisions_from(
        state,
        [ParticipantSpec(participant_id="s", kind="human", role="r", capabilities={"synthesize"})],
    )
    d = one(state, crit("chair"), chair_decisions=chairs)
    assert d.value == 4 and d.targets == ["e3"]
    assert d.ext["distribution"] == {"a": 1, "b": 2}


def test_chair_rejects_off_scale_decision() -> None:
    state = ledger(
        ("a", 1), extra=[{"kind": "decision", "speaker": "s", "criterion_id": "c", "value": 9}]
    )
    with pytest.raises(ValidationFailed, match="not on the criterion"):
        one(state, crit("chair"), chair_decisions={"c": state.event("e2")})


def test_chair_without_decision_falls_back_to_median() -> None:
    d = one(ledger(("a", 1), ("b", 3), ("c", 5)), crit("chair"))
    assert d.value == 3 and d.ext["fallback"] == "median"


def test_none_records_distribution_only() -> None:
    d = one(ledger(("a", 1), ("b", 3)), crit("none"))
    assert d.value is None and d.ext["distribution"] == {"a": 1, "b": 3}


def test_unassessed_and_system_stances_excluded() -> None:
    d = one(ledger(("system", 3)), crit("median"))
    assert d.value is None and d.ext["unassessed"] is True and d.targets == []


def test_latest_stance_counts_and_off_scale_is_listed() -> None:
    d = one(ledger(("a", 1), ("a", 5), ("b", 7)), crit("median"))
    assert d.value == 5 and d.ext["excluded"] == ["e3"]
