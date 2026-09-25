"""Programs: reusable review configurations (architecture §23.1).

A ``Program`` holds the rubric, the panel roles, the protocol and the reports
for one kind of review. A ``Submission`` is the work under review and a
``ReviewJob`` links it to the run that reviews it. Compliance checks,
imported programs and revision links arrive with the slices that read them
(S3.05, S3.02, S3.12), so no field here lacks a consumer (rule 15).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from protoneo.sdk import Capability, Confidentiality, Criterion, ProtocolSpec

__all__ = [
    "REPORT_TEMPLATES",
    "JobRole",
    "PolicyAck",
    "Program",
    "ProgramKind",
    "ProgramSource",
    "ReviewJob",
    "RoleTemplate",
    "Submission",
    "protocol_names",
]

ProgramKind = Literal["venue", "self_check", "advisor", "course", "proposal", "internal"]
ProgramSource = Literal["built_in", "custom"]
JobRole = Literal["author", "advisor", "reviewer", "organizer", "instructor"]

REPORT_TEMPLATES: frozenset[str] = frozenset({"author_report"})
"""Report templates the app can build. ``Program.reports`` names a subset."""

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
    source: ProgramSource = "custom"

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = _unique("criterion_id", [c.criterion_id for c in self.criteria])
        unknown = sorted(set(self.reports) - REPORT_TEMPLATES)
        if unknown:
            known = sorted(REPORT_TEMPLATES)
            problems.append(f"unknown report templates {unknown}; known: {known}")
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


class Submission(_Model):
    """The work under review. ``source_ids[0]`` is the main document."""

    submission_id: str
    program_id: str
    title: str
    source_ids: list[str] = Field(min_length=1)
    created_at: str


class PolicyAck(_Model):
    """P-04: the user acknowledged the venue-policy warning before launch.

    ``cloud_ack`` is the second acknowledgment a venue program needs before
    it may run on cloud models.
    """

    acknowledged_at: str = Field(min_length=1)
    text_version: str = Field(min_length=1)
    cloud_ack: bool = False


class ReviewJob(_Model):
    """Links a submission to the run that reviews it, for one user role."""

    job_id: str
    submission_id: str
    program_id: str
    role: JobRole
    run_id: str
    policy_ack: PolicyAck | None = None
    created_at: str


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
