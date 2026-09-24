"""Programs: reusable review configurations (architecture §23.1).

A ``Program`` holds the rubric, the panel roles, the protocol and the reports
for one kind of review. This is the M1 subset of §23.1; submissions, jobs,
compliance checks and program sources arrive with their slices.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from protoneo.sdk import Capability, Confidentiality, Criterion, ProtocolSpec

__all__ = ["Program", "ProgramKind", "RoleTemplate", "protocol_names"]

ProgramKind = Literal["venue", "self_check", "advisor", "course", "proposal", "internal"]

_ID = r"^[a-z][a-z0-9_]*$"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RoleTemplate(_Model):
    """One panel seat. Casting turns it into a ``ParticipantSpec``.

    ``persona_file`` names a template under ``apps/review/policy/prompts``.
    ``lineup_role`` is the lineup key that picks the model, such as
    ``panel.technical`` or ``synthesizer``.
    """

    role_id: str = Field(pattern=_ID)
    display_role: str = Field(min_length=1)
    persona_file: str = Field(pattern=r"^[a-z][a-z0-9_]*\.md$")
    capabilities: set[Capability] = Field(min_length=1)
    lineup_role: str = Field(min_length=1)
    tools: list[str] = []


class Program(_Model):
    program_id: str = Field(pattern=_ID)
    name: str = Field(min_length=1)
    kind: ProgramKind
    criteria: list[Criterion] = Field(min_length=1)
    panel: list[RoleTemplate] = Field(min_length=1)
    protocol: ProtocolSpec
    confidentiality: Confidentiality = "confidential"
    min_model_families: int = Field(default=1, ge=1)
    reports: list[str] = []

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = _unique("criterion_id", [c.criterion_id for c in self.criteria])
        problems += _unique("role_id", [r.role_id for r in self.panel])
        synthesizers = [r.role_id for r in self.panel if "synthesize" in r.capabilities]
        judges = [r.role_id for r in self.panel if r.capabilities & {"synthesize", "adjudicate"}]
        chair = [c.criterion_id for c in self.criteria if c.decision_rule == "chair"]
        if chair and not judges:
            problems.append(
                f"criteria {chair} use decision_rule 'chair' but no role has the "
                "synthesize or adjudicate capability"
            )
        names = protocol_names(self.protocol)
        if "synthesize" in names and len(synthesizers) != 1:
            problems.append(
                f"a synthesize phase needs exactly one synthesize role, found {synthesizers}"
            )
        if names & {"independent", "vote"} and not any(
            "assess" in r.capabilities for r in self.panel
        ):
            problems.append("the protocol asks for assessments but no role can assess")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def role(self, role_id: str) -> RoleTemplate:
        for r in self.panel:
            if r.role_id == role_id:
                return r
        raise KeyError(role_id)


def protocol_names(spec: ProtocolSpec | dict[str, Any]) -> set[str]:
    """Every protocol name in ``spec``, descending into ``phases`` of composite protocols."""
    node = spec.model_dump() if isinstance(spec, ProtocolSpec) else spec
    names = {str(node.get("name", ""))}
    for phase in node.get("params", {}).get("phases", []):
        names |= protocol_names(phase)
    return names


def _unique(field: str, values: list[str]) -> list[str]:
    dupes = sorted(v for v, n in Counter(values).items() if n > 1)
    return [f"duplicate {field}: {dupes}"] if dupes else []
