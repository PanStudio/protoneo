"""``vote``: every assessing participant casts one stance per criterion (§7.2).

Voters see the ledger anonymized, so a vote can weigh the arguments made so
far without weighing who made them. The kernel turns the stances into
decisions by each criterion's ``decision_rule`` (see ``aggregate``).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from protoneo.protocols.base import Protocol, Step, Stop, TurnKind
from protoneo.protocols.independent import single_step_outcome
from protoneo.protocols.state import RunState

__all__ = ["Vote", "VoteParams"]


class VoteParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    quorum: int | None = Field(default=None, ge=1)
    """Accepted votes needed to complete. ``None`` means every voter."""


class Vote(Protocol):
    name = "vote"
    Params = VoteParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, VoteParams)
        if state.steps:
            return single_step_outcome(state, p.quorum)
        if not state.spec.criteria:
            return Stop(reason="completed", detail="no criteria to vote on")
        voters = [x.participant_id for x in state.spec.participants if "assess" in x.capabilities]
        if not voters or (p.quorum is not None and p.quorum > len(voters)):
            return Stop(
                reason="quorum_failed",
                detail=f"{len(voters)} eligible voters, quorum {p.quorum or 'all'}",
            )
        agenda = state.criteria_agenda()
        requests = [
            state.request(
                self.name,
                pid,
                TurnKind.VOTE,
                phase="vote",
                round=0,
                visibility="anonymized",
                agenda=agenda,
            )
            for pid in voters
        ]
        return Step(requests=requests)
