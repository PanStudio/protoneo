"""Kernel draft validation (§8.6): each rule with a passing and a failing case."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from protoneo.core.errors import ContractViolation
from protoneo.core.spec import Citation
from protoneo.core.turns import TurnKind
from protoneo.ledger.types import LedgerEventDraft
from protoneo.ledger.views import LedgerView
from protoneo.policy import ALLOWED_KINDS, resolve_drafts

Check = Callable[..., list[str]]
_KINDS = [
    "claim", "evidence", "support", "challenge", "question", "answer", "concession",
    "retract", "correction", "stance", "ruling", "decision", "note",
]  # fmt: skip


def d(local_id: str, kind: str, *targets: str, **kw: Any) -> LedgerEventDraft:
    return LedgerEventDraft(local_id=local_id, kind=kind, targets=list(targets), **kw)


def test_allowed_kinds_match_the_architecture_table() -> None:
    table = {k.value: sorted(v) for k, v in ALLOWED_KINDS.items()}
    assert table == {
        "assess": sorted({"claim", "evidence", "question", "stance", "note"}),
        "respond": sorted(set(_KINDS) - {"ruling", "decision"}),
        "cross_examine": sorted({"challenge", "question", "claim", "note"}),
        "synthesize": sorted({"note", "support", "decision"}),
        "adjudicate": sorted({"ruling", "decision", "note"}),
        "vote": ["stance"],
        "interview": sorted({"answer", "note"}),
        "write": ["note"],
        "clerk": sorted({"claim", "evidence", "stance", "question", "challenge", "note"}),
        "moderate": ["note"],
    }


@pytest.mark.parametrize("turn", list(TurnKind))
def test_kind_outside_the_allowed_set_is_rejected(check: Check, turn: TurnKind) -> None:
    banned = sorted(set(_KINDS) - ALLOWED_KINDS[turn])[0]
    problems = check([d("n1", banned)], kind=turn)
    assert any("is not allowed" in p for p in problems)
    ok = check([d("n1", "note")], kind=turn) if "note" in ALLOWED_KINDS[turn] else []
    assert not any("is not allowed" in p for p in ok)


def test_synthesize_decides_only_chair_criteria(check: Check) -> None:
    chair = d("x1", "decision", criterion_id="q2", value="y")
    median = d("x1", "decision", criterion_id="q1", value=3)
    assert check([chair], kind=TurnKind.SYNTHESIZE, speaker="p_chair") == []
    assert check([median], kind=TurnKind.SYNTHESIZE, speaker="p_chair")
    assert check([median], kind=TurnKind.ADJUDICATE, speaker="p_chair") == []


def test_ruling_needs_adjudicator_and_outcome(check: Check) -> None:
    ruling = d("r1", "ruling", "e4", ext={"outcome": "upheld"})
    assert check([ruling], kind=TurnKind.ADJUDICATE, speaker="p_chair") == []
    assert check([ruling], kind=TurnKind.ADJUDICATE, speaker="p_b")
    bad = d("r1", "ruling", "e4", ext={"outcome": "maybe"})
    assert check([bad], kind=TurnKind.ADJUDICATE, speaker="p_chair")


def test_targets_resolve_to_visible_events_or_earlier_local_ids(check: Check) -> None:
    ok = [d("c1", "claim"), d("v1", "evidence", "c1", "e1")]
    assert check(ok) == []
    assert check([d("v1", "evidence", "e99")])
    assert check([d("v1", "evidence", "v1")])
    assert check([d("v1", "evidence", "c1"), d("c1", "claim")])


def test_blind_view_hides_other_speakers_events(check: Check) -> None:
    assert check([d("v1", "evidence", "e3")], visibility="blind") == []
    assert check([d("v1", "evidence", "e1")], visibility="blind")


def test_local_ids_are_unique_and_do_not_shadow_event_ids(check: Check) -> None:
    assert check([d("c1", "claim"), d("c2", "claim")]) == []
    assert check([d("c1", "claim"), d("c1", "claim")])
    assert check([d("e1", "claim")])


def test_addressed_to_resolves_to_participants(check: Check, make_view: Any) -> None:
    label = make_view("p_a").label_for("p_b")
    assert check([d("q1", "question", addressed_to=[label])]) == []
    assert check([d("q1", "question", addressed_to=["Panelist Q"])])


def test_resolve_drafts_maps_labels_to_ids(make_view: Callable[..., LedgerView]) -> None:
    view = make_view("p_a")
    label = view.label_for("p_c")
    [out] = resolve_drafts([d("q1", "question", addressed_to=[label, "p_b"])], view)
    assert out.addressed_to == ["p_c", "p_b"]
    with pytest.raises(ContractViolation):
        resolve_drafts([d("q1", "question", addressed_to=["nobody"])], view)


def test_citation_event_ids_must_be_visible(check: Check) -> None:
    good = d("n1", "note", citations=[Citation(event_id="e3")])
    assert check([good], visibility="blind") == []
    bad = d("n1", "note", citations=[Citation(event_id="e1")])
    assert check([bad], visibility="blind")


def test_criterion_must_exist(check: Check) -> None:
    assert check([d("c1", "claim", criterion_id="q1")]) == []
    assert check([d("c1", "claim", criterion_id="q9")])


@pytest.mark.parametrize(
    ("fields", "ok"),
    [
        ({"criterion_id": "q1", "value": 3}, True),
        ({"criterion_id": "q2", "value": "x"}, True),
        ({"criterion_id": "q1", "value": 5}, False),
        ({"criterion_id": "q1", "value": 2.5}, False),
        ({"criterion_id": "q1", "value": "3"}, False),
        ({"criterion_id": "q2", "value": "z"}, False),
        ({"criterion_id": "q1"}, False),
        ({"value": 3}, False),
    ],
)
def test_stance_value_is_on_scale(check: Check, fields: dict[str, Any], ok: bool) -> None:
    assert (check([d("s1", "stance", **fields)], speaker="p_c") == []) is ok


def test_confidence_is_between_zero_and_one(check: Check) -> None:
    base = {"local_id": "s1", "kind": "stance", "criterion_id": "q1", "value": 3}
    assert check([LedgerEventDraft(**base, confidence=1.0)], speaker="p_c") == []
    bad = LedgerEventDraft.model_construct(**base, confidence=1.5)
    assert check([bad], speaker="p_c")


def test_retract_targets_only_own_events(check: Check) -> None:
    assert check([d("x1", "retract", "e3")]) == []
    assert check([d("x1", "retract", "e1")])
    assert check([d("x1", "retract")])
    assert check([d("c1", "claim"), d("x1", "retract", "c1")])


def test_concession_targets_challenges_of_own_events(check: Check) -> None:
    assert check([d("x1", "concession", "e4")]) == []
    assert check([d("x1", "concession", "e7")]) == []
    assert check([d("x1", "concession", "e1")])
    assert check([d("x1", "concession", "e4")], speaker="p_c")
    assert check([d("x1", "concession")])


def test_messages_name_the_local_id(check: Check) -> None:
    [msg] = check([d("z7", "evidence", "e99")])
    assert msg.startswith("z7 (evidence): ") and "e99" in msg
