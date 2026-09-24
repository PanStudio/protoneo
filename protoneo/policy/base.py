"""The policy seam between the kernel and an app (architecture §15.4).

A policy decides what a turn must output (``contract``), may render the
prompt itself (``render``), and turns the parsed output into ledger event
drafts (``interpret``). Whatever a policy returns, the kernel still runs
``validate_drafts`` on the drafts, so no app can bypass the §8.6 rules.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.errors import ContractViolation
from protoneo.core.spec import ParticipantSpec, RunSpec
from protoneo.core.turns import TurnRequest
from protoneo.ledger.types import LedgerEventDraft
from protoneo.ledger.views import LedgerView

__all__ = ["ContractViolation", "OutputContract", "Policy", "RenderedPrompt", "Strictness"]

Strictness = Literal["strict", "flag"]


class OutputContract(BaseModel):
    """The JSON Schema a turn's output must match, plus prompt instructions for it."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    schema_: dict[str, Any] = Field(alias="schema")
    instructions: str
    examples: list[dict[str, Any]] = []


class RenderedPrompt(BaseModel):
    """A complete prompt for one turn, when a policy renders it itself."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    user: str


class Policy(ABC):
    """An app's rules for turn output. ``version`` enters cache keys and the spec hash.

    ``strictness`` sets how unverified citations are handled (§8.7): ``strict``
    turns them into violations and a retry, ``flag`` commits them with their
    status.
    """

    name: ClassVar[str]
    version: ClassVar[str]
    strictness: ClassVar[Strictness] = "flag"

    def system_rules(self, participant: ParticipantSpec, spec: RunSpec) -> str:
        """Extra system prompt rules for ``participant``. Empty by default."""
        return ""

    @abstractmethod
    def contract(
        self, req: TurnRequest, participant: ParticipantSpec, spec: RunSpec
    ) -> OutputContract:
        """The output contract for this turn."""

    def render(self, req: TurnRequest, view: LedgerView, spec: RunSpec) -> RenderedPrompt | None:
        """A custom prompt, or ``None`` to let the kernel render its default prompt."""
        return None

    @abstractmethod
    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        """Map parsed turn output to drafts. Raise ``ContractViolation`` on bad output.

        ``addressed_to`` may hold view labels such as ``Panelist B``; the
        executor maps them to participant IDs with ``resolve_drafts`` after
        ``validate_drafts`` passes.
        """
