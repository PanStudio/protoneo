"""The protocol contract (architecture §7.1).

A protocol is a pure scheduler. ``next(state, params)`` looks at a ``RunState``
and returns either the next ``Step`` (a batch of turn requests) or a ``Stop``.
It never calls a model, reads the clock or touches IO (I-5), so the same state
always yields the same result and a run can be replayed and resumed by
recomputation.

``TurnKind``, ``AgendaItem``, ``TurnRequest`` and ``make_turn_id`` are defined
in ``protoneo.core.turns`` so layers below ``protocols`` can read them, and are
re-exported here.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, ClassVar, Literal, Self
from typing import Protocol as TypingProtocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from protoneo.core.spec import ProtocolSpec
from protoneo.core.turns import AgendaItem, TurnKind, TurnRequest, Visibility, make_turn_id

if TYPE_CHECKING:
    from protoneo.protocols.state import RunState

__all__ = [
    "CONTINUE_REASONS",
    "AgendaItem",
    "Protocol",
    "ProtocolBuilder",
    "Step",
    "Stop",
    "StopReason",
    "TurnKind",
    "TurnRequest",
    "Visibility",
    "make_turn_id",
]

StopReason = Literal[
    "completed", "consensus", "stalemate", "budget", "max_steps", "quorum_failed", "cancelled"
]

CONTINUE_REASONS: frozenset[str] = frozenset({"completed", "consensus", "stalemate"})
"""Stop reasons after which a ``sequence`` moves on to its next phase."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Step(_Model):
    requests: list[TurnRequest] = Field(min_length=1)
    barrier: Literal["all", "quorum"] = "all"
    quorum: int | None = Field(default=None, ge=1)
    human_wait: Literal["block", "skip_after"] = "block"
    human_timeout_s: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        paths = {r.protocol_path for r in self.requests}
        if len(paths) != 1:
            raise ValueError(f"all requests of a step share one protocol_path, got {sorted(paths)}")
        ids = [r.turn_id for r in self.requests]
        if len(set(ids)) != len(ids):
            raise ValueError("turn IDs within a step must be unique")
        if self.barrier == "quorum" and self.quorum is None:
            raise ValueError("barrier 'quorum' needs a quorum")
        return self

    @property
    def protocol_path(self) -> str:
        """The path of the protocol that scheduled this step, for the step row."""
        return self.requests[0].protocol_path


class Stop(_Model):
    reason: StopReason
    detail: str = ""


class ProtocolBuilder(TypingProtocol):
    """What a composite protocol needs to turn a child ``ProtocolSpec`` into a protocol."""

    def build(self, spec: ProtocolSpec) -> tuple[Protocol, BaseModel]: ...


class Protocol(ABC):
    """A pure scheduler. Subclasses set ``name`` and ``Params`` and implement ``next``.

    Precondition of ``next``: every turn of the latest step in ``state`` is
    terminal. The runtime executes pending turns before it schedules again, so
    a protocol never has to decide what to do about a step still in flight.
    """

    name: ClassVar[str]
    Params: ClassVar[type[BaseModel]]

    @classmethod
    def create(cls, builder: ProtocolBuilder) -> Self:
        """Construct the protocol. Composite protocols keep ``builder`` for their children."""
        return cls()

    def check(self, params: BaseModel) -> None:  # noqa: B027
        """Validate ``params`` beyond their model, for example child specs. Default: nothing."""

    @abstractmethod
    def next(self, state: RunState, params: BaseModel) -> Step | Stop: ...

    def params_of[P: BaseModel](self, params: BaseModel, kind: type[P]) -> P:
        """``params`` narrowed to this protocol's ``Params`` type."""
        if not isinstance(params, kind):
            raise TypeError(
                f"protocol {self.name!r} expects {kind.__name__}, got {type(params).__name__}"
            )
        return params
