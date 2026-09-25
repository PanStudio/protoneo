"""The respond contract offers a concession only where the kernel's own-event rule accepts one.

The debate agenda names the speaker's disputed claims with the open challenges against
them; the review contract turns those into the only allowed concession targets.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from apps.review.policy import ReviewPolicy
from apps.review.policy import contracts as c
from protoneo.core.errors import ContractViolation
from protoneo.core.spec import RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.state import LedgerState
from protoneo.ledger.views import LedgerView
from protoneo.policy import validate_drafts
from protoneo.protocols.moderated_debate import debate_agendas


def _concession(target: str) -> dict[str, Any]:
    action = {"type": "concession", "targets": [target], "addressed_to": [], "text": "Right."}
    return {"actions": [action | {"evidence": [], "polarity": None}], "score_updates": []}


def _request(
    make_req: Callable[..., TurnRequest], spec: RunSpec, state: LedgerState, pid: str
) -> TurnRequest:
    pids = [p.participant_id for p in spec.participants]
    agenda = debate_agendas(state, state.cruxes(spec.criteria, 0.25), pids).get(pid, [])
    return make_req(TurnKind.RESPOND, pid, "anonymized").model_copy(update={"agenda": agenda})


def _walk(node: Any) -> list[list[Any]]:
    found: list[list[Any]] = []
    if isinstance(node, dict):
        if "enum" in node:
            found.append(node["enum"])
        for value in node.values():
            found += _walk(value)
    elif isinstance(node, list):
        for value in node:
            found += _walk(value)
    return found


@pytest.mark.parametrize("pid", ["p_technical", "p_skeptic"])
def test_contract_concessions_match_the_own_event_rule(
    pid: str,
    spec: RunSpec,
    make_view: Callable[..., LedgerView],
    make_req: Callable[..., TurnRequest],
) -> None:
    view = make_view(pid, "anonymized")
    req = _request(make_req, spec, view.state, pid)
    policy = ReviewPolicy()
    contract = policy.contract(req, spec.participants[0], spec)
    offered = c.concedable(req.agenda)
    # e1 by p_technical has the open challenge e5; p_skeptic has nothing to concede.
    assert offered == (["e5"] if pid == "p_technical" else [])
    has_concession = any("concession" in e for e in _walk(contract.schema_))
    assert has_concession == bool(offered)
    assert ("may target only e5" in contract.instructions) == bool(offered)
    for target in [e.event_id for e in view.state.events]:
        output = _concession(target)
        schema_ok = Draft202012Validator(contract.schema_).is_valid(output)
        try:
            drafts = policy.interpret(req, output, view, spec)
        except ContractViolation:
            assert not schema_ok, target
            continue
        assert schema_ok, target
        assert validate_drafts(drafts, req, view, spec, speaker=pid) == [], target
