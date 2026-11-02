"""RunState: everything a protocol may look at when it schedules (architecture §7.1).

The runtime rebuilds a ``RunState`` from store rows before every scheduling
call. The global step index of the next step is ``len(steps)`` at the root.
Composite protocols hand each child a sub-state from ``for_path``: its steps
and turns are only those under the child's protocol path, while
``next_step_index`` and the seed stream stay global.

Protocol paths: a step scheduled by the root protocol carries the root
protocol's name (``"independent"``). A ``sequence`` gives phase ``i`` the path
``f"{parent}/{i}:{child_name}"`` (``"sequence/1:vote"``). ``RunState`` at the
root has ``protocol_path == ""``, which covers every step.
"""

from __future__ import annotations

import random
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from protoneo.core.canonical import sha256_hex
from protoneo.core.spec import RunSpec, Usage
from protoneo.ledger.state import LedgerState
from protoneo.protocols.base import AgendaItem, TurnKind, TurnRequest, Visibility, make_turn_id

__all__ = [
    "TERMINAL_TURN_STATUSES",
    "RunState",
    "StepSummary",
    "TurnStatus",
    "TurnSummary",
]

TurnStatus = Literal[
    "pending", "running", "awaiting_human", "accepted", "failed", "cancelled", "skipped"
]
TERMINAL_TURN_STATUSES: frozenset[str] = frozenset({"accepted", "failed", "cancelled", "skipped"})


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TurnSummary(_Model):
    turn_id: str
    participant_id: str
    kind: TurnKind
    phase: str
    round: int = Field(ge=0)
    step_index: int = Field(ge=0)
    status: TurnStatus


class StepSummary(_Model):
    step_index: int = Field(ge=0)
    protocol_path: str
    as_of_seq: int = Field(ge=0)
    status: str
    turn_ids: list[str] = []


def _under(path: str, prefix: str) -> bool:
    return not prefix or path == prefix or path.startswith(prefix + "/")


class RunState(BaseModel):
    """The scheduling view of one run. Immutable; equal states schedule equally (I-5)."""

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    run_id: str = Field(min_length=1)
    spec: RunSpec
    ledger: LedgerState
    turns: dict[str, TurnSummary] = {}
    steps: list[StepSummary] = []
    usage: Usage = Field(default_factory=Usage)
    protocol_path: str = ""
    next_step_index: int = Field(default=0, ge=0)

    @model_validator(mode="before")
    @classmethod
    def _default_next_index(cls, data: Any) -> Any:
        if isinstance(data, dict) and "next_step_index" not in data:
            data = {**data, "next_step_index": len(data.get("steps") or [])}
        return data

    @model_validator(mode="after")
    def _index_covers_steps(self) -> RunState:
        if self.next_step_index < len(self.steps):
            raise ValueError("next_step_index cannot be below the number of steps")
        return self

    def rng(self, salt: str) -> random.Random:
        """A generator seeded from the spec seed, the global step count and ``salt``."""
        digest = sha256_hex(f"{self.spec.seed}:{self.next_step_index}:{salt}")
        return random.Random(int(digest[:16], 16))

    def for_path(self, path: str) -> RunState:
        """The sub-state a child protocol at ``path`` decides from."""
        steps = [s for s in self.steps if _under(s.protocol_path, path)]
        kept = {t for s in steps for t in s.turn_ids}
        turns = {k: v for k, v in self.turns.items() if k in kept}
        return self.model_copy(update={"steps": steps, "turns": turns, "protocol_path": path})

    def path_for(self, name: str) -> str:
        """The path a leaf protocol called ``name`` stamps on its steps."""
        return self.protocol_path or name

    def latest_step(self) -> StepSummary | None:
        return self.steps[-1] if self.steps else None

    def step_turns(self, step: StepSummary) -> list[TurnSummary]:
        """Known turns of ``step`` in its listed order."""
        return [self.turns[t] for t in step.turn_ids if t in self.turns]

    def accepted_count(self, step: StepSummary) -> int:
        return sum(1 for t in self.step_turns(step) if t.status == "accepted")

    def request(
        self,
        name: str,
        participant_id: str,
        kind: TurnKind,
        *,
        phase: str,
        round: int,
        visibility: Visibility,
        agenda: list[AgendaItem] | None = None,
        instructions: str = "",
        require_basis_for_change: bool = False,
        rationale: str = "",
    ) -> TurnRequest:
        """A request for the next step, scheduled by the leaf protocol ``name``."""
        return TurnRequest(
            turn_id=make_turn_id(self.run_id, self.next_step_index, participant_id, kind),
            participant_id=participant_id,
            kind=kind,
            phase=phase,
            round=round,
            agenda=agenda or [],
            visibility=visibility,
            as_of_seq=self.ledger.seq,
            instructions=instructions,
            protocol_path=self.path_for(name),
            require_basis_for_change=require_basis_for_change,
            rationale=rationale,
        )

    def panel_spoke_since(self, seq: int) -> bool:
        """Whether a participant who can respond spoke after ``seq``, outside an interview."""
        panel = {p.participant_id for p in self.spec.participants if "respond" in p.capabilities}
        return any(
            ev.seq > seq and ev.speaker in panel and "probe" not in ev.ext
            for ev in self.ledger.events
        )

    def criteria_agenda(self) -> list[AgendaItem]:
        """One agenda item per criterion of the spec, in spec order."""
        return [AgendaItem(kind="criterion", ref=c.criterion_id) for c in self.spec.criteria]
