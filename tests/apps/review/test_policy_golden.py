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
        basis = {"decisive_weakness": "w1", "strongest_strength": None}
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


def test_the_case_for_rejection_needs_a_quote(
    spec: RunSpec, make_view: Callable[..., LedgerView], make_req: Callable[..., TurnRequest]
) -> None:
    output, speaker = _assess(spec)
    bare = {"text": "It might not generalize.", "evidence": []}
    with pytest.raises(ContractViolation, match="strongest_reason_to_reject"):
        ReviewPolicy().interpret(
            make_req(TurnKind.ASSESS, speaker, "open"),
            {**output, "strongest_reason_to_reject": bare}, make_view(speaker, "open"), spec,
        )  # fmt: skip


def test_only_the_merit_criterion_lists_caps(spec: RunSpec) -> None:
    merit = [cr for cr in spec.criteria if c.capped(cr)]
    others = [cr for cr in spec.criteria if c.graded(cr) and not c.capped(cr)]
    assert [cr.criterion_id for cr in merit] == ["overall_merit"] and others
    assert "Caps:" not in c.assess_instructions(others)
    assert "under Caps" not in c.assess_instructions(others)
    text = c.assess_instructions(merit)
    assert '"overall_merit": a critical decisive weakness (w1, w2, ...) that is hard' in text
    assert "A higher value is lowered to the cap" in text
    assert "Your reject case argues one side, so it sets no cap" in text


def test_only_a_listed_weakness_caps_merit_not_the_reject_case(
    spec: RunSpec, make_view: Callable[..., LedgerView], make_req: Callable[..., TurnRequest]
) -> None:
    """The reject case is an advocate's case and always reads major, so capping from it set
    every merit score from its fixability label; a listed weakness with the same labels caps."""
    case = json.loads((Path(__file__).parent / "golden" / "assess_score_over_cap.json").read_text())
    output, speaker = dict(case["output"]), case["speaker"]
    hard = {"severity": "major", "fixability": "hard"}
    output["strongest_reason_to_reject"] = output["strongest_reason_to_reject"] | hard
    output["weaknesses"] = [output["weaknesses"][0] | hard, *output["weaknesses"][1:]]

    def merit(decisive: str) -> tuple[Any, Any]:
        scores = [s | {"decisive_weakness": decisive} if s["criterion_id"] == "overall_merit"
                  else s for s in output["scores"]]  # fmt: skip
        drafts = ReviewPolicy().interpret(
            make_req(TurnKind.ASSESS, speaker, "open"), {**output, "scores": scores},
            make_view(speaker, "open"), spec,
        )  # fmt: skip
        [stance] = [d for d in drafts if d.kind == "stance" and d.criterion_id == "overall_merit"]
        return stance.value, stance.ext.get("review", {}).get("capped_from")

    cap = c.ceiling(next(cr for cr in spec.criteria if c.capped(cr)), "major", "hard")
    assert merit("r1") == (4, None)
    assert merit("w1") == (cap, 4)


def test_a_critical_weakness_that_is_hard_to_fix_caps_merit_at_the_bottom(spec: RunSpec) -> None:
    merit = next(cr for cr in spec.criteria if c.capped(cr))
    low = merit.scale.denormalize(0.0)
    assert c.ceiling(merit, "critical", "hard") == low
    assert c.ceiling(merit, "major", "hard") > low
    assert c.ceiling(merit, "critical", "moderate") == c.ceiling(merit, "major", "moderate")
    assert c.ceiling(merit, "minor", "hard") is None
