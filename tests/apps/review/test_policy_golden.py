"""ReviewPolicy golden tests: contract JSON in, ledger drafts or violations out.

Each ``golden/*.json`` holds ``turn``, ``speaker``, ``visibility``, ``output``
and either ``drafts`` (the expected drafts, defaults omitted) or ``violations``
(substrings the ContractViolation messages must contain). Valid cases must
also pass the kernel's ``validate_drafts``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from apps.review.policy import ReviewPolicy
from apps.review.policy import contracts as c
from apps.review.programs import builtin_program_ids, load_program
from protoneo.core.errors import ContractViolation
from protoneo.core.spec import Criterion, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.views import LedgerView
from protoneo.policy import ALLOWED_KINDS, validate_drafts

GOLDEN = sorted((Path(__file__).parent / "golden").glob("*.json"))


@pytest.mark.parametrize("path", GOLDEN, ids=[p.stem for p in GOLDEN])
def test_golden(
    path: Path,
    spec: RunSpec,
    make_view: Callable[..., LedgerView],
    make_req: Callable[..., TurnRequest],
) -> None:
    case = json.loads(path.read_text(encoding="utf-8"))
    kind = TurnKind(case["turn"])
    req = make_req(kind, case["speaker"], case["visibility"])
    view = make_view(case["speaker"], case["visibility"])
    policy = ReviewPolicy()
    if "violations" in case:
        with pytest.raises(ContractViolation) as err:
            policy.interpret(req, case["output"], view, spec)
        text = "\n".join(err.value.messages)
        for expected in case["violations"]:
            assert expected in text
        return
    drafts = policy.interpret(req, case["output"], view, spec)
    got = [d.model_dump(mode="json", exclude_defaults=True) for d in drafts]
    assert got == case["drafts"]
    assert validate_drafts(drafts, req, view, spec, speaker=case["speaker"]) == []


def test_golden_set_covers_every_contract() -> None:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in GOLDEN]
    assert len(cases) >= 12
    for turn in ("assess", "respond", "synthesize"):
        outcomes = {"drafts" in x for x in cases if x["turn"] == turn}
        assert outcomes == {True, False}, turn


def _objects(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for value in node.values():
            yield from _objects(value)
    elif isinstance(node, list):
        for value in node:
            yield from _objects(value)


@pytest.mark.parametrize("turn", [TurnKind.ASSESS, TurnKind.RESPOND, TurnKind.SYNTHESIZE])
def test_contracts_are_strict_json_schema(
    turn: TurnKind, spec: RunSpec, make_req: Callable[..., TurnRequest]
) -> None:
    req = make_req(turn, "p_technical", "open")
    contract = ReviewPolicy().contract(req, spec.participants[0], spec)
    Draft202012Validator.check_schema(contract.schema_)
    for obj in _objects(contract.schema_):
        assert obj["additionalProperties"] is False
        assert sorted(obj["required"]) == sorted(obj["properties"])
    assert contract.instructions


def test_other_turn_kinds_fall_back_to_generic(
    spec: RunSpec, make_req: Callable[..., TurnRequest]
) -> None:
    req = make_req(TurnKind.VOTE, "p_technical", "open")
    contract = ReviewPolicy().contract(req, spec.participants[0], spec)
    kinds = contract.schema_["properties"]["events"]["items"]["properties"]["kind"]["enum"]
    assert set(kinds) <= ALLOWED_KINDS[TurnKind.VOTE]


def _samples(criterion: Criterion) -> list[Any]:
    scale = criterion.scale
    levels = scale.levels()
    if levels is not None:
        return list(levels)
    return [scale.min, scale.max] if scale.kind == "numeric" else ["any text"]


_CRITERIA = [(pid, cr) for pid in builtin_program_ids() for cr in load_program(pid).criteria]


@pytest.mark.parametrize(
    ("program_id", "criterion"), _CRITERIA, ids=[f"{p}.{x.criterion_id}" for p, x in _CRITERIA]
)
def test_every_scale_level_is_expressible(
    program_id: str, criterion: Criterion, build_spec: Callable[..., RunSpec]
) -> None:
    spec = build_spec(load_program(program_id))
    score = Draft202012Validator(c.assess_schema(spec.criteria)["properties"]["scores"]["items"])
    update = Draft202012Validator(
        c.respond_schema(spec.criteria)["properties"]["score_updates"]["items"]
    )
    for value in _samples(criterion):
        item = {"criterion_id": criterion.criterion_id, "value": value}
        item |= {"confidence": 0.5, "reason": "r"}
        basis = {"decisive_concern": "c1", "strongest_strength": None}
        assert list(score.iter_errors(item | basis)) == [], value
        assert list(update.iter_errors({**item, "basis": []})) == [], value
        assert criterion.scale.contains(value)


def test_chair_criterion_gets_a_synthesizer_decision(
    spec: RunSpec, make_view: Callable[..., LedgerView], make_req: Callable[..., TurnRequest]
) -> None:
    chair = spec.criteria[0].model_copy(update={"decision_rule": "chair"})
    chair_spec = spec.model_copy(update={"criteria": [chair, *spec.criteria[1:]]})
    base = json.loads((Path(__file__).parent / "golden/synthesize_valid.json").read_text())
    decision = {"criterion_id": "overall_merit", "value": 3, "reason": "Split panel."}
    output = base["output"] | {"decisions": [decision | {"events": ["e2", "e4"]}]}
    req = make_req(TurnKind.SYNTHESIZE, "p_synthesizer", "open")
    view = make_view("p_synthesizer", "open")
    policy = ReviewPolicy()
    schema = policy.contract(req, chair_spec.participants[-1], chair_spec).schema_
    items = schema["properties"]["decisions"]["items"]
    assert items["properties"]["criterion_id"]["enum"] == ["overall_merit"]
    drafts = policy.interpret(req, output, view, chair_spec)
    assert (drafts[-1].kind, drafts[-1].value, drafts[-1].ext) == (
        "decision",
        3,
        {"method": "chair"},
    )
    assert validate_drafts(drafts, req, view, chair_spec, speaker="p_synthesizer") == []
    with pytest.raises(ContractViolation, match="exactly one decision"):
        policy.interpret(req, base["output"] | {"decisions": []}, view, chair_spec)


def _assess(spec: RunSpec) -> tuple[dict[str, Any], str]:
    case = json.loads((Path(__file__).parent / "golden" / "assess_valid.json").read_text())
    return dict(case["output"]), case["speaker"]


def test_a_scoped_seat_scores_only_its_criteria(
    spec: RunSpec, make_view: Callable[..., LedgerView], make_req: Callable[..., TurnRequest]
) -> None:
    output, speaker = _assess(spec)
    first = spec.criteria[0].criterion_id
    scoped = spec.model_copy(update={"policy_params": {"seat_criteria": {speaker: [first]}}})
    req = make_req(TurnKind.ASSESS, speaker, "open")
    view = make_view(speaker, "open")
    with pytest.raises(ContractViolation, match="is not one of"):
        ReviewPolicy().interpret(req, output, view, scoped)
    only = [s for s in output["scores"] if s["criterion_id"] == first]
    drafts = ReviewPolicy().interpret(req, {**output, "scores": only}, view, scoped)
    assert [d.criterion_id for d in drafts if d.kind == "stance"] == [first]


def test_a_score_below_the_top_needs_no_flaw_and_is_never_changed(
    spec: RunSpec, make_view: Callable[..., LedgerView], make_req: Callable[..., TurnRequest]
) -> None:
    """A sound contribution of modest significance meets a lower label honestly, so no
    concern is required below the top, and the seat's value is the stance's value: no
    severity or fixability label moves a score."""
    output, speaker = _assess(spec)
    concerns = [x | {"severity": "critical", "fixability": "hard"} for x in output["concerns"]]
    scores = [s | {"decisive_concern": None} for s in output["scores"]]
    scores[0] |= {"decisive_concern": "c2", "value": 4}
    drafts = ReviewPolicy().interpret(
        make_req(TurnKind.ASSESS, speaker, "open"),
        {**output, "concerns": concerns, "scores": scores}, make_view(speaker, "open"), spec,
    )  # fmt: skip
    stances = {d.criterion_id: d for d in drafts if d.kind == "stance"}
    assert {cid: d.value for cid, d in stances.items()} == {
        s["criterion_id"]: s["value"] for s in scores
    }
    assert stances["overall_merit"].targets == ["c2", "s1"]
    assert all(not d.ext for d in stances.values())


def test_the_instructions_set_no_target_rate_and_no_reject_case(spec: RunSpec) -> None:
    from apps.review.policy.rules import venue_rules

    text = c.assess_instructions(spec.criteria, "skeptic").split("Criteria:")[0]
    assert "reject" not in text.lower()
    assert "Caps" not in text
    rules = venue_rules({"name": "V", "accept_rate": 0.2, "topics": ["storage"]})
    assert "20%" not in rules and "Do not aim at an acceptance rate" in rules


def test_synthesis_disposes_every_major_concern(
    spec: RunSpec, make_view: Callable[..., LedgerView], make_req: Callable[..., TurnRequest]
) -> None:
    view = make_view("p_synthesizer", "open")
    major = [
        e.event_id for e in view.events
        if e.kind == "claim" and "weakness" in e.tags
        and e.ext.get("review", {}).get("severity") in ("major", "critical")
    ]  # fmt: skip
    assert major, "the fixture ledger needs a major concern"
    base = json.loads((Path(__file__).parent / "golden/synthesize_valid.json").read_text())
    req = make_req(TurnKind.SYNTHESIZE, "p_synthesizer", "open")
    with pytest.raises(ContractViolation, match="leaves out the major or critical concerns"):
        ReviewPolicy().interpret(req, base["output"] | {"dispositions": []}, view, spec)
    kept = [{"events": major, "disposition": "uncertain", "note": "Open."}]
    drafts = ReviewPolicy().interpret(req, base["output"] | {"dispositions": kept}, view, spec)
    assert drafts[0].ext["synthesis"]["dispositions"] == kept
