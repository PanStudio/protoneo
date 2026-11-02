"""The human chair of a review (D-31): the seat and the two gates a launch can add.

A chair does not assess or score. They can intervene at any time, and each gate holds the
run until they continue. The gates are added to the program's protocol at launch, so a
program stays a description of the review and a run records how it was chaired.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal, get_args

from protoneo.sdk import ParticipantSpec, ProtocolSpec

__all__ = ["ALL_GATES", "CHAIR_ID", "GateId", "chair_participant", "with_gates"]

CHAIR_ID = "p_chair"
GateId = Literal["assessments", "cruxes"]
ALL_GATES: tuple[GateId, ...] = get_args(GateId)

_ASSESSMENTS: dict[str, Any] = {
    "label": "The independent assessments are in",
    "instructions": (
        "Read what each panelist found on their own before they see each other. Challenge a "
        "claim, ask a panelist something or leave a note from any passage, then continue to "
        "the debate. Your items go on the panel's agenda."
    ),
}
_CRUXES: dict[str, Any] = {
    "label": "The debate has settled what it can",
    "instructions": (
        "Check the open disagreements before the synthesis is written. Anything you put to a "
        "panelist now reopens the debate, and you get this choice again after they answer. "
        "Continue when the synthesis can start."
    ),
    "reask": True,
}


def chair_participant() -> ParticipantSpec:
    return ParticipantSpec(
        participant_id=CHAIR_ID, kind="human", role="Chair", capabilities={"moderate"},
    )  # fmt: skip


def _gate(params: dict[str, Any]) -> dict[str, Any]:
    return {"name": "human_gate", "params": params}


def with_gates(protocol: ProtocolSpec, gates: Sequence[GateId]) -> ProtocolSpec:
    """``protocol`` with the chosen gates: ``assessments`` after the independent phase when
    something follows it, and ``cruxes`` before the synthesis. A protocol that is not a
    ``sequence`` has no such phases to sit between and stays as it is."""
    if protocol.name != "sequence" or not gates:
        return protocol
    phases: list[Any] = []
    source = list(protocol.params.get("phases", []))
    for i, phase in enumerate(source):
        name = phase["name"]
        if name == "synthesize" and "cruxes" in gates:
            phases.append(_gate(_CRUXES))
        phases.append(phase)
        if name == "independent" and "assessments" in gates and i + 1 < len(source):
            phases.append(_gate(_ASSESSMENTS))
    return protocol.model_copy(update={"params": {**protocol.params, "phases": phases}})
