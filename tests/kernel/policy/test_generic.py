"""GenericPolicy: valid JSON Schema contracts that map one-to-one onto drafts."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from protoneo.core.errors import ContractViolation
from protoneo.core.spec import RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.views import LedgerView
from protoneo.policy import ALLOWED_KINDS, GenericPolicy, validate_drafts


def _objects(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for value in node.values():
            yield from _objects(value)
    elif isinstance(node, list):
        for value in node:
            yield from _objects(value)


@pytest.mark.parametrize("turn", list(TurnKind))
def test_contracts_are_valid_strict_json_schema(
    turn: TurnKind, spec: RunSpec, make_req: Callable[..., TurnRequest]
) -> None:
    req = make_req(turn)
    contract = GenericPolicy().contract(req, spec.participant("p_a"), spec)
    Draft202012Validator.check_schema(contract.schema_)
    for obj in _objects(contract.schema_):
        assert obj["additionalProperties"] is False
        assert sorted(obj["required"]) == sorted(obj["properties"])
    kinds = contract.schema_["properties"]["events"]["items"]["properties"]["kind"]["enum"]
    assert set(kinds) <= ALLOWED_KINDS[turn]
    assert contract.instructions


def test_synthesize_offers_decision_only_with_a_chair_criterion(
    spec: RunSpec, make_req: Callable[..., TurnRequest]
) -> None:
    req = make_req(TurnKind.SYNTHESIZE)
    no_chair = spec.model_copy(update={"criteria": spec.criteria[:1]})
    policy, p = GenericPolicy(), spec.participant("p_chair")
    enum = ["properties", "events", "items", "properties", "kind", "enum"]

    def kinds(s: RunSpec) -> Any:
        node: Any = policy.contract(req, p, s).schema_
        for key in enum:
            node = node[key]
        return node

    assert "decision" in kinds(spec)
    assert "decision" not in kinds(no_chair)


def _event(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "local_id": "c1", "kind": "claim", "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    return base | kw


def test_interpret_maps_one_to_one(
    spec: RunSpec, make_req: Callable[..., TurnRequest], make_view: Callable[..., LedgerView]
) -> None:
    req, view = make_req(TurnKind.RESPOND), make_view("p_a")
    label = view.label_for("p_b")
    cite = {"span_id": "s1", "event_id": None, "quote": "exact words"}
    output = {
        "events": [
            _event(text="A point.", citations=[cite], tags=["t"]),
            _event(local_id="q1", kind="question", targets=["c1"], addressed_to=[label]),
            _event(local_id="s1", kind="stance", criterion_id="q1", value=2, confidence=0.5),
        ]
    }
    drafts = GenericPolicy().interpret(req, output, view, spec)
    assert [x.local_id for x in drafts] == ["c1", "q1", "s1"]
    assert drafts[0].citations[0].span_id == "s1" and drafts[0].ext == {}
    assert drafts[1].addressed_to == [label]
    assert (drafts[2].value, drafts[2].confidence) == (2, 0.5)
    assert validate_drafts(drafts, req, view, spec, speaker="p_a") == []


def test_ruling_outcome_lands_in_ext(
    spec: RunSpec, make_req: Callable[..., TurnRequest], make_view: Callable[..., LedgerView]
) -> None:
    req, view = make_req(TurnKind.ADJUDICATE, speaker="p_chair"), make_view("p_chair")
    output = {"events": [_event(kind="ruling", targets=["e4"], ext={"outcome": "overturned"})]}
    [draft] = GenericPolicy().interpret(req, output, view, spec)
    assert draft.ext == {"outcome": "overturned"}


@pytest.mark.parametrize(
    "output",
    [
        {},
        {"events": [_event(kind="ruling")]},
        {"events": [_event(extra=1)]},
        {"events": [_event(confidence=2.0)]},
        {"events": [_event(local_id="")]},
    ],
)
def test_bad_output_raises_contract_violation(
    output: dict[str, Any],
    spec: RunSpec,
    make_req: Callable[..., TurnRequest],
    make_view: Callable[..., LedgerView],
) -> None:
    with pytest.raises(ContractViolation) as err:
        GenericPolicy().interpret(make_req(TurnKind.RESPOND), output, make_view(), spec)
    assert err.value.messages
