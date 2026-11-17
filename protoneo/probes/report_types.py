"""Report templates, bindings and report revisions (architecture §10.2).

A template names its sections, the structured fields it binds from the record
and the participant who writes the prose. ``structured`` in a ``Report`` is
filled only from bindings (I-10, D-17); writers produce section prose and
nothing else. Selectors pick record content for a section prompt (``include``)
or for an ``event_list`` binding:

- ``decisions``: the latest ``system`` decision per criterion
- ``cruxes``: open criterion and claim cruxes
- ``stance_history``: every stance in sequence order
- ``claims`` or ``claims:tag=<tag>``: valid claims, optionally sharing a tag, that are
  verified or backed by another participant's verified citation (rule 6)
"""

from __future__ import annotations

from typing import Any, Literal, NamedTuple, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from protoneo.core.spec import Citation, ParticipantSpec
from protoneo.ledger.types import Verification

__all__ = [
    "BindingSource",
    "FieldBinding",
    "Report",
    "ReportSection",
    "ReportStatus",
    "ReportTemplate",
    "SectionSpec",
    "SectionStatus",
    "Selector",
    "parse_selector",
]

BindingSource = Literal["decision", "distribution", "metric", "event_list"]
SectionStatus = Literal["done", "failed", "edited"]
ReportStatus = Literal["building", "completed", "partial", "edited", "failed"]

_SELECTOR_NAMES = frozenset({"decisions", "cruxes", "stance_history", "claims", "notes"})
_PATH = r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$"


class Selector(NamedTuple):
    name: str
    tag: str | None = None


def parse_selector(text: str) -> Selector:
    """Parse ``decisions``, ``cruxes``, ``stance_history``, ``claims``, ``claims:tag=x`` or
    ``notes:tag=x``."""
    name, _, arg = text.strip().partition(":")
    if name not in _SELECTOR_NAMES:
        raise ValueError(f"unknown selector {text!r}; use one of {sorted(_SELECTOR_NAMES)}")
    if not arg:
        if name == "notes":
            raise ValueError("selector 'notes' needs a tag, as notes:tag=<tag>")
        return Selector(name)
    key, _, tag = arg.partition("=")
    if name not in ("claims", "notes") or key != "tag" or not tag:
        raise ValueError(
            f"selector {text!r} takes no argument except claims:tag=<tag> or notes:tag=<tag>"
        )
    return Selector(name, tag)


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SectionSpec(_Model):
    section_id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=1)
    instructions: str
    required: bool = True
    max_words: int = Field(default=400, ge=1)
    include: list[str] = []

    @field_validator("include")
    @classmethod
    def _selectors(cls, value: list[str]) -> list[str]:
        for s in value:
            parse_selector(s)
        return value


class FieldBinding(_Model):
    field: str = Field(pattern=_PATH)
    """Dotted path in ``Report.structured``."""
    source: BindingSource
    ref: str = Field(min_length=1)
    """A criterion ID (decision, distribution), a dotted metric path, or a selector."""

    @model_validator(mode="after")
    def _selector_ref(self) -> Self:
        if self.source == "event_list":
            parse_selector(self.ref)
        return self


class ReportTemplate(_Model):
    template_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]+$")
    audience: str
    title: str = Field(min_length=1)
    sections: list[SectionSpec]
    bindings: list[FieldBinding] = []
    writer: ParticipantSpec

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        ids = [s.section_id for s in self.sections]
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate section_id in {ids}")
        fields = [b.field for b in self.bindings]
        for i, a in enumerate(fields):
            for b in fields[i + 1 :]:
                if a == b or a.startswith(b + ".") or b.startswith(a + "."):
                    raise ValueError(f"binding fields {a!r} and {b!r} overlap")
        if "write" not in self.writer.capabilities:
            raise ValueError("the report writer needs the 'write' capability")
        if self.writer.kind != "ai":
            raise ValueError("the report writer must be an AI participant")
        return self

    def binding_for(self, source: BindingSource, ref: str) -> FieldBinding | None:
        return next((b for b in self.bindings if b.source == source and b.ref == ref), None)


class ReportSection(_Model):
    """One written section. ``citations`` carry kernel verification statuses (§8.7)."""

    section_id: str
    title: str
    body_md: str = ""
    citations: list[Citation] = []
    verification: Verification = "not_applicable"
    status: SectionStatus
    turn_id: str | None = None
    error: str | None = None


class Report(_Model):
    """One stored revision. ``body`` is the rendered Markdown."""

    report_id: str
    run_id: str
    template_id: str
    revision: int
    status: ReportStatus
    sections: list[ReportSection]
    structured: dict[str, Any]
    protected_fields: list[str] = []
    body: str = ""
    edited_by: str | None = None
    created_at: str = ""
    error: str | None = None
    """Why a ``failed`` revision stopped, for example ``interrupted`` by a server stop."""

    def section(self, section_id: str) -> ReportSection | None:
        return next((s for s in self.sections if s.section_id == section_id), None)
