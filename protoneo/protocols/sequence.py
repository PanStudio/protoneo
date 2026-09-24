"""``sequence``: run child protocols in order (§7.2).

Phase ``i`` decides from ``state.for_path(f"{path}/{i}:{name}")`` only, so a
child sees its own steps and nothing else. ``next`` walks the phases from the
first on every call: a phase that already stopped recomputes the same stop
from its sub-state, which keeps scheduling a pure function of state with no
memo. A phase stopping with ``completed``, ``consensus`` or ``stalemate``
hands over to the next; any other stop ends the sequence.
"""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.spec import ProtocolSpec
from protoneo.protocols.base import CONTINUE_REASONS, Protocol, ProtocolBuilder, Step, Stop
from protoneo.protocols.state import RunState

__all__ = ["Sequence", "SequenceParams"]


class SequenceParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    phases: list[ProtocolSpec] = Field(min_length=1)


class Sequence(Protocol):
    name = "sequence"
    Params = SequenceParams

    def __init__(self, builder: ProtocolBuilder) -> None:
        self._builder = builder

    @classmethod
    def create(cls, builder: ProtocolBuilder) -> Self:
        return cls(builder)

    def check(self, params: BaseModel) -> None:
        for phase in self.params_of(params, SequenceParams).phases:
            self._builder.build(phase)

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, SequenceParams)
        base = state.path_for(self.name)
        outcomes: list[str] = []
        for i, phase in enumerate(p.phases):
            child, child_params = self._builder.build(phase)
            result = child.next(state.for_path(f"{base}/{i}:{phase.name}"), child_params)
            if isinstance(result, Step):
                return result
            if result.reason not in CONTINUE_REASONS:
                detail = f"{phase.name}:{result.reason}"
                if result.detail:
                    detail += f" ({result.detail})"
                return Stop(reason=result.reason, detail="; ".join([*outcomes, detail]))
            outcomes.append(f"{phase.name}:{result.reason}")
        return Stop(reason="completed", detail="; ".join(outcomes))
