"""``synthesize``: one turn by the synthesizer over the ledger view (§7.2).

The synthesizer sees the ledger ``open``: roles are visible, models never
are. It emits a synthesis note and, for criteria decided by ``chair``, a
decision. The kernel aggregates every other criterion. If a chair's item
reopened the debate after a synthesis, the panel has spoken since, so the
synthesis runs again and the newest note is the one that counts.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from protoneo.core.errors import ValidationFailed
from protoneo.protocols.base import Protocol, Step, Stop, TurnKind
from protoneo.protocols.independent import single_step_outcome
from protoneo.protocols.state import RunState

__all__ = ["Synthesize", "SynthesizeParams", "resolve_synthesizer"]


class SynthesizeParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    participant_id: str | None = None
    """The synthesizer. ``None`` means the only participant with ``synthesize`` capability."""


def resolve_synthesizer(state: RunState, participant_id: str | None) -> str:
    """The synthesizing participant. Raises ``ValidationFailed`` if missing or ambiguous."""
    if participant_id is not None:
        found = state.spec.participant(participant_id)
        if "synthesize" not in found.capabilities:
            raise ValidationFailed(
                f"participant {participant_id!r} lacks the synthesize capability"
            )
        return participant_id
    able = [p.participant_id for p in state.spec.participants if "synthesize" in p.capabilities]
    if len(able) != 1:
        raise ValidationFailed(
            "synthesize needs exactly one participant with the synthesize capability, "
            f"found {able}; set params.participant_id"
        )
    return able[0]


class Synthesize(Protocol):
    name = "synthesize"
    Params = SynthesizeParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, SynthesizeParams)
        last = state.latest_step()
        if last is not None and not state.panel_spoke_since(last.as_of_seq):
            return single_step_outcome(state, None)
        pid = resolve_synthesizer(state, p.participant_id)
        request = state.request(
            self.name,
            pid,
            TurnKind.SYNTHESIZE,
            phase="synthesize",
            round=len(state.steps),
            visibility="open",
            agenda=state.criteria_agenda(),
        )
        return Step(requests=[request])
