"""RunSpec and friends: every validator fails and passes, and hashing is order-free."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from protoneo.core.errors import NotFound
from protoneo.core.spec import (
    Criterion,
    ParticipantSpec,
    ProtocolSpec,
    RunSpec,
    Scale,
)


def _participant(pid: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "participant_id": pid,
        "kind": "ai",
        "role": "analyst",
        "model": "local/model-a",
        "capabilities": ["assess", "respond"],
    }
    base.update(kw)
    return base


def _spec(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "app": "demo",
        "title": "Demo run",
        "sources": ["src_a"],
        "criteria": [
            {
                "criterion_id": "overall",
                "title": "Overall merit",
                "scale": {"kind": "numeric", "min": 1, "max": 5, "step": 1},
            }
        ],
        "participants": [_participant("p_one"), _participant("p_two")],
        "protocol": {"name": "independent", "params": {}},
        "policy": "generic",
        "seed": 7,
    }
    base.update(kw)
    return base


# Scale consistency

GOOD_SCALES = [
    {"kind": "numeric", "min": 0, "max": 1},
    {"kind": "numeric", "min": 1, "max": 10, "step": 0.5},
    {"kind": "ordinal", "labels": ["low", "mid", "high"]},
    {"kind": "ordinal", "min": 1, "max": 3, "step": 1, "labels": ["a", "b", "c"]},
    {"kind": "ordinal", "min": 1, "max": 6, "step": 1},
    {"kind": "categorical", "options": ["x", "y"]},
    {"kind": "boolean"},
    {"kind": "text"},
]

BAD_SCALES = [
    {"kind": "numeric", "min": 1},
    {"kind": "numeric", "min": 5, "max": 1},
    {"kind": "numeric", "min": 0, "max": 1, "step": 0.3},
    {"kind": "numeric", "min": 0, "max": 1, "step": -1},
    {"kind": "numeric", "min": 0, "max": 1, "labels": ["a", "b"]},
    {"kind": "ordinal", "min": 1, "max": 3},
    {"kind": "ordinal", "min": 1, "max": 3, "step": 1, "labels": ["a", "b"]},
    {"kind": "ordinal", "labels": ["only"]},
    {"kind": "ordinal", "labels": ["a", "a"]},
    {"kind": "ordinal", "labels": ["a", "b"], "options": ["c", "d"]},
    {"kind": "categorical", "options": ["x"]},
    {"kind": "categorical", "options": ["x", "x"]},
    {"kind": "categorical", "options": ["x", "y"], "min": 0},
    {"kind": "boolean", "options": ["yes", "no"]},
    {"kind": "text", "min": 0, "max": 1},
]


@pytest.mark.parametrize("raw", GOOD_SCALES)
def test_consistent_scales_pass(raw: dict[str, Any]) -> None:
    Scale.model_validate(raw)


@pytest.mark.parametrize("raw", BAD_SCALES)
def test_inconsistent_scales_fail(raw: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="inconsistent"):
        Scale.model_validate(raw)


# Criterion rule vs scale


def test_decision_rule_must_fit_scale() -> None:
    cat = {"kind": "categorical", "options": ["a", "b"]}
    with pytest.raises(ValidationError, match="ordered scale"):
        Criterion(criterion_id="c", title="C", scale=Scale.model_validate(cat))
    ok = Criterion(
        criterion_id="c",
        title="C",
        scale=Scale.model_validate(cat),
        decision_rule="majority",
    )
    assert ok.decision_rule == "majority"
    with pytest.raises(ValidationError, match="free text"):
        Criterion(
            criterion_id="t",
            title="T",
            scale=Scale(kind="text"),
            decision_rule="majority",
        )
    Criterion(
        criterion_id="t", title="T", scale=Scale(kind="text"), decision_rule="none"
    )


# Participants


def test_ai_participant_needs_model() -> None:
    with pytest.raises(ValidationError, match="needs a model"):
        ParticipantSpec.model_validate(_participant("p_x", model=None))
    ParticipantSpec.model_validate(_participant("p_x"))
    human = _participant("p_h", kind="human", model=None)
    assert ParticipantSpec.model_validate(human).model is None


def test_reserved_participant_id_rejected() -> None:
    with pytest.raises(ValidationError, match="reserved"):
        ParticipantSpec.model_validate(_participant("system"))


def test_participant_ids_unique() -> None:
    with pytest.raises(ValidationError, match="duplicate participant_id"):
        RunSpec.model_validate(
            _spec(participants=[_participant("p_one"), _participant("p_one")])
        )
    RunSpec.model_validate(_spec())


def test_criterion_ids_unique() -> None:
    crit = _spec()["criteria"][0]
    with pytest.raises(ValidationError, match="duplicate criterion_id"):
        RunSpec.model_validate(_spec(criteria=[crit, crit]))


def test_chair_rule_needs_synthesizer_or_adjudicator() -> None:
    chair = {
        "criterion_id": "verdict",
        "title": "Verdict",
        "scale": {"kind": "categorical", "options": ["go", "stop"]},
        "decision_rule": "chair",
    }
    with pytest.raises(ValidationError, match="synthesize or adjudicate"):
        RunSpec.model_validate(_spec(criteria=[chair]))
    for cap in ("synthesize", "adjudicate"):
        chair_holder = _participant("p_chair", capabilities=[cap])
        spec = RunSpec.model_validate(
            _spec(criteria=[chair], participants=[_participant("p_one"), chair_holder])
        )
        assert spec.criterion("verdict").decision_rule == "chair"


def test_unknown_fields_rejected() -> None:
    with pytest.raises(ValidationError, match="extra"):
        RunSpec.model_validate(_spec(temprature=0.2))


def test_lookup_helpers() -> None:
    spec = RunSpec.model_validate(_spec())
    assert spec.participant("p_two").participant_id == "p_two"
    with pytest.raises(NotFound):
        spec.participant("p_missing")
    with pytest.raises(NotFound):
        spec.criterion("missing")


# Hashing


def _reverse_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _reverse_keys(value[k]) for k in reversed(list(value))}
    if isinstance(value, list):
        return [_reverse_keys(v) for v in value]
    return value


def test_spec_hash_ignores_key_order_and_set_order() -> None:
    raw = _spec(policy_params={"b": 1, "a": {"y": 2.5, "x": [1, 2]}}, meta={"k": "v"})
    forward = RunSpec.model_validate(raw)
    backward_raw = _reverse_keys(raw)
    for p in backward_raw["participants"]:
        p["capabilities"] = list(reversed(p["capabilities"]))
    backward = RunSpec.model_validate(backward_raw)
    assert list(backward_raw) != list(raw)
    assert forward.spec_hash() == backward.spec_hash()
    assert len(forward.spec_hash()) == 64


def test_spec_hash_changes_with_content() -> None:
    assert (
        RunSpec.model_validate(_spec()).spec_hash()
        != RunSpec.model_validate(_spec(seed=8)).spec_hash()
    )


def test_nested_protocol_spec_hashes_like_plain_dict() -> None:
    child = ProtocolSpec(name="independent", params={"quorum": 2})
    as_model = ProtocolSpec(name="sequence", params={"phases": [child]})
    as_dict = ProtocolSpec(
        name="sequence",
        params={"phases": [{"params": {"quorum": 2}, "name": "independent"}]},
    )
    a = RunSpec.model_validate(_spec(protocol=as_model))
    b = RunSpec.model_validate(_spec(protocol=as_dict))
    assert a.spec_hash() == b.spec_hash()


def test_spec_is_immutable() -> None:
    spec = RunSpec.model_validate(_spec())
    with pytest.raises(ValidationError):
        spec.seed = 3  # type: ignore[misc]
