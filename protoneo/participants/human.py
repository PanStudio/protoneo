"""Human turns (§8.5): the task a human sees, and the two ways a human answers.

A structured answer goes through exactly the checks an AI answer does: the policy's
contract and interpretation, kernel validation and quote verification. Free text becomes
a ``transcript`` source, and a ``clerk`` turn by an AI participant extracts events whose
citations point into that transcript, so the human's own words stay the evidence. The
events are then attributed to the human.
"""

from __future__ import annotations

from typing import Any

from protoneo.core.spec import ParticipantSpec, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.views import LedgerView
from protoneo.participants.executor import TurnContext
from protoneo.participants.outcome import TurnOutcome
from protoneo.participants.render import render_user
from protoneo.policy.validate import ALLOWED_KINDS

__all__ = ["CLERK_INSTRUCTIONS", "attribute", "clerk_for", "clerk_request", "human_task"]

CLERK_INSTRUCTIONS = (
    "The source is what a human participant answered to the task below. Record their answer "
    "as events, in their own terms: every claim, stance, question or challenge they make, with "
    "citations that quote the source word for word. Add nothing they did not say, and do not "
    "judge it. A stance value must be one the human stated."
)
_SOURCE_NOTE = "(The sources are open in the source viewer.)"


def human_task(req: TurnRequest, ctx: TurnContext) -> dict[str, Any]:
    """What the UI shows a human for ``req``: the rendered task and the answer's schema."""
    view = LedgerView.build(
        ctx.ledger, viewer_id=req.participant_id, visibility=req.visibility,
        participants=ctx.spec.participants, seed=ctx.spec.seed, as_of_seq=req.as_of_seq,
    )  # fmt: skip
    contract = ctx.policy.contract(req, ctx.participant, ctx.spec)
    return {
        "turn_id": req.turn_id, "participant_id": req.participant_id, "kind": req.kind.value,
        "phase": req.phase, "label": req.rationale, "instructions": req.instructions,
        "prompt": render_user(req, view, ctx.spec, contract, _SOURCE_NOTE),
        "schema": contract.schema_, "contract": contract.instructions,
    }  # fmt: skip


def clerk_for(spec: RunSpec) -> ParticipantSpec | None:
    """The run's clerk: the first AI participant with the ``clerk`` capability."""
    return next(
        (p for p in spec.participants if p.kind == "ai" and "clerk" in p.capabilities), None
    )


def clerk_request(req: TurnRequest, clerk: ParticipantSpec, task_prompt: str) -> TurnRequest:
    """The clerk turn that reads a human's free-text answer to ``req``."""
    return req.model_copy(
        update={
            "turn_id": f"{req.turn_id}:clerk", "participant_id": clerk.participant_id,
            "kind": TurnKind.CLERK,
            "instructions": f"{CLERK_INSTRUCTIONS}\n\nThe task the human answered:\n{task_prompt}",
        }
    )  # fmt: skip


def attribute(outcome: TurnOutcome, req: TurnRequest) -> TurnOutcome:
    """The clerk's outcome as the human's turn ``req``. Events the human's turn kind may
    not emit turn the outcome into a failure that names them."""
    allowed = ALLOWED_KINDS[req.kind]
    bad = sorted({e.kind for e in outcome.events if e.kind not in allowed})
    events = [
        e.model_copy(update={"speaker": req.participant_id, "turn_id": req.turn_id})
        for e in outcome.events
    ]
    violations = list(outcome.violations)
    if bad:
        violations.append(f"a {req.kind.value} turn may not record {bad}")
    status = "accepted" if outcome.status == "accepted" and not bad else "failed"
    return outcome.model_copy(
        update={
            "turn_id": req.turn_id, "participant_id": req.participant_id, "kind": req.kind,
            "events": events, "violations": violations, "status": status,
        }
    )  # fmt: skip
