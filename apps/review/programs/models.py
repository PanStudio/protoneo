"""Programs: reusable review configurations (architecture §23.1).

A ``Program`` holds the rubric, the panel roles, the protocol and the reports
for one kind of review. A ``Submission`` is the work under review and a
``ReviewJob`` links it to the run that reviews it. Readers of the import
fields (rule 15): launch refuses a ``draft`` program, the review policy
renders ``venue`` topics and assessment aspects, the offline-form exporter
fills ``review_form`` and intake compliance reads the page limit and anonymity.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from protoneo.sdk import Capability, Citation, Criterion, ProtocolSpec, Scale

__all__ = [
    "REPORT_TEMPLATES",
    "FormField",
    "ImportOrigin",
    "JobRole",
    "Program",
    "ProgramKind",
    "ProgramSource",
    "ProgramStatus",
    "ReviewForm",
    "ReviewJob",
    "RoleTemplate",
    "Submission",
    "VenueProfile",
    "protocol_names",
    "yes_no_labels",
]

ProgramKind = Literal["venue", "self_check", "advisor", "course", "proposal", "internal"]
ProgramSource = Literal["built_in", "custom"]
ProgramStatus = Literal["draft", "confirmed"]
JobRole = Literal["author", "advisor", "reviewer", "organizer", "instructor"]

REPORT_TEMPLATES: frozenset[str] = frozenset({"author_report", "reviewer_report"})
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
    criteria: list[str] = []
    """The criteria this seat scores (D-38); empty means every criterion."""


class FormField(_Model):
    """One question of an external review form and where its answer comes from.

    ``question`` is the exact title the form prints, so an exporter can find
    it. ``source`` says who answers: a ``criterion`` decided by the panel, a
    report ``section`` the writer fills, or a ``human`` the panel never scores.
    For a criterion choice, ``values[i]`` is the scale value of ``options[i]``.
    """

    field_id: str = Field(pattern=_ID)
    question: str = Field(min_length=1)
    instructions: str = ""
    kind: Literal["choice", "text", "confirm"]
    required: bool
    options: list[str] = []
    source: Literal["criterion", "section", "human"]
    ref: str | None = None
    values: list[float | int | str | bool] = []

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.kind == "choice" and not self.options:
            raise ValueError(f"choice field {self.field_id!r} has no options")
        if self.source in ("criterion", "section") and not self.ref:
            raise ValueError(f"{self.source} field {self.field_id!r} needs a ref")
        if self.source == "human" and self.ref is not None:
            raise ValueError(f"human field {self.field_id!r} takes no ref")
        if self.source == "criterion" and self.kind == "choice":
            if len(self.values) != len(self.options):
                raise ValueError(
                    f"field {self.field_id!r} needs one value per option "
                    f"({len(self.options)}), found {len(self.values)}"
                )
        elif self.values:
            raise ValueError(f"field {self.field_id!r} takes values only for a criterion choice")
        return self


class ReviewForm(_Model):
    """The venue's own review form, filled by an exporter from a run."""

    format: Literal["linklings"]
    fields: list[FormField] = Field(min_length=1)


class VenueProfile(_Model):
    """What a call for papers states about submissions and what the PC assesses.

    Intake compliance reads the page limit, ``references_count_toward_limit``,
    ``double_blind`` and the two reference requirements: ``references_need_link``
    flags a reference with no DOI or link, ``references_need_all_authors`` flags one
    that abbreviates its author list with "et al.".
    """

    name: str = Field(min_length=1)
    page_limit: int | None = Field(default=None, ge=1)
    references_count_toward_limit: bool = False
    double_blind: bool = False
    references_need_link: bool = False
    references_need_all_authors: bool = False
    topics: list[str] = []
    assessment_aspects: list[str] = []
    submission_rules: list[str] = []

    @model_validator(mode="before")
    @classmethod
    def _drop_retired_keys(cls, data: Any) -> Any:
        """Profiles stored before D-44 carry an ``accept_rate`` that seats were told as a
        target. A base rate is not evidence about one submission, so nothing reads it."""
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k != "accept_rate"}
        return data


class ImportOrigin(_Model):
    """Where an imported program came from, for the human who confirms it.

    ``evidence`` maps each criterion field to the verified quotes from the
    ingested form (source ``form_source_id``) that support its description.
    """

    form_source_id: str
    cfp: str | None = None
    model: str
    evidence: dict[str, list[Citation]] = {}


class Program(_Model):
    program_id: str = Field(pattern=_ID)
    name: str = Field(min_length=1)
    kind: ProgramKind
    criteria: list[Criterion] = Field(min_length=1)
    panel: list[RoleTemplate] = Field(min_length=1)
    protocol: ProtocolSpec
    min_model_families: int = Field(default=1, ge=1)
    reports: list[str] = []
    source: ProgramSource = "custom"
    review_form: ReviewForm | None = None
    venue: VenueProfile | None = None
    status: ProgramStatus = "confirmed"
    origin: ImportOrigin | None = None

    @model_validator(mode="before")
    @classmethod
    def _drop_retired_keys(cls, data: Any) -> Any:
        """Programs stored before D-34 carry a ``confidentiality`` key nothing reads."""
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k != "confidentiality"}
        return data

    @model_validator(mode="before")
    @classmethod
    def _label_yes_no(cls, data: Any) -> Any:
        """Programs imported before boolean scales took labels name their values only in
        the form, so a yes/no decision showed as ``True``; give the scale the form's words."""
        if not isinstance(data, dict) or not data.get("review_form"):
            return data
        try:
            form = ReviewForm.model_validate(data["review_form"])
            criteria = [Criterion.model_validate(c) for c in data.get("criteria", [])]
        except ValueError:
            return data
        words = {
            f.ref: yes_no_labels(f.options, f.values)
            for f in form.fields
            if f.source == "criterion" and f.kind == "choice"
            and sorted(f.values, key=str) == [False, True]
        }  # fmt: skip
        labelled = [
            c.model_copy(update={"scale": Scale(kind="boolean", labels=words[c.criterion_id])})
            if c.scale.kind == "boolean" and not c.scale.labels and c.criterion_id in words
            else c
            for c in criteria
        ]
        return data | {"criteria": labelled}

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = _unique("criterion_id", [c.criterion_id for c in self.criteria])
        problems += _form_problems(self.review_form, self.criteria)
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


class ReviewJob(_Model):
    """Links a submission to the run that reviews it, for one user role."""

    job_id: str
    submission_id: str
    program_id: str
    role: JobRole
    run_id: str
    created_at: str


def yes_no_labels(options: Sequence[str], values: Sequence[Any]) -> list[str]:
    """The option texts of a yes/no form question as boolean scale labels, false first."""
    by_value = {bool(v): o for v, o in zip(values, options, strict=True)}
    return [by_value[False], by_value[True]]


def protocol_names(spec: ProtocolSpec | dict[str, Any]) -> set[str]:
    """Every protocol name in ``spec``, descending into ``phases`` of composite protocols."""
    node = spec.model_dump() if isinstance(spec, ProtocolSpec) else spec
    names = {str(node.get("name", ""))}
    for phase in node.get("params", {}).get("phases", []):
        names |= protocol_names(phase)
    return names


def _form_problems(form: ReviewForm | None, criteria: list[Criterion]) -> list[str]:
    """Every criterion field names a criterion and every value lies on its scale."""
    if form is None:
        return []
    problems = _unique("form field_id", [f.field_id for f in form.fields])
    by_id = {c.criterion_id: c for c in criteria}
    for f in form.fields:
        if f.source != "criterion":
            continue
        criterion = by_id.get(str(f.ref))
        if criterion is None:
            problems.append(f"form field {f.field_id!r} names unknown criterion {f.ref!r}")
            continue
        off = [v for v in f.values if not criterion.scale.contains(v)]
        if off:
            problems.append(
                f"form field {f.field_id!r} has values {off} off the scale of {f.ref!r}"
            )
    return problems


def _unique(field: str, values: list[str]) -> list[str]:
    dupes = sorted(v for v, n in Counter(values).items() if n > 1)
    return [f"duplicate {field}: {dupes}"] if dupes else []
