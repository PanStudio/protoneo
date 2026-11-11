"""The shared data vocabulary: run specs, participants, criteria, sources.

All models are immutable and reject unknown fields, so a typo in a spec fails
loudly instead of being ignored. ``RunSpec`` is pure content: it has no run ID,
and ``spec_hash()`` identifies it by its canonical JSON. Architecture §5.3,
§6.1, §7, §8.1 and §12.2 define these shapes.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from protoneo.core.canonical import canonical_json, sha256_hex, to_plain
from protoneo.core.errors import NotFound
from protoneo.core.scale import Scale, ScaleKind, ScaleValue

__all__ = [
    "RESERVED_PARTICIPANT_IDS",
    "Budget",
    "Capability",
    "Citation",
    "CitationStatus",
    "Criterion",
    "DecisionRule",
    "InferenceParams",
    "LLMCacheMode",
    "Locator",
    "OutlineEntry",
    "ParticipantKind",
    "ParticipantSpec",
    "ProtocolSpec",
    "RunSpec",
    "Scale",
    "ScaleKind",
    "ScaleValue",
    "SourceKind",
    "SourceSummary",
    "Span",
    "Usage",
]

DecisionRule = Literal["median", "mean", "majority", "chair", "none"]
CitationStatus = Literal["verified", "unverified", "missing_span", "not_checked"]
SourceKind = Literal["document", "text", "transcript", "dataset", "url"]
ParticipantKind = Literal["ai", "human"]
Capability = Literal[
    "assess", "respond", "synthesize", "adjudicate", "moderate", "write", "clerk"
]
LLMCacheMode = Literal["off", "capture", "record", "replay", "replay_strict"]

RESERVED_PARTICIPANT_IDS: frozenset[str] = frozenset({"system"})
"""Speaker IDs the kernel keeps for itself (``system`` speaks for aggregate decisions)."""

_NAME = r"^[a-z][a-z0-9_]*$"
_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _plain_dict(value: dict[str, Any]) -> dict[str, Any]:
    plain: dict[str, Any] = to_plain(value)
    return plain


# Criteria


class Criterion(_Model):
    """A question the panel must decide, on a scale, resolved by ``decision_rule``."""

    criterion_id: str = Field(pattern=_ID)
    title: str = Field(min_length=1)
    description: str = ""
    scale: Scale
    decision_rule: DecisionRule = "median"
    weight: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _rule_fits_scale(self) -> Self:
        rule, kind = self.decision_rule, self.scale.kind
        if rule in ("median", "mean") and not self.scale.ordered:
            raise ValueError(
                f"decision_rule {rule!r} needs an ordered scale, not {kind!r}"
            )
        if rule == "majority" and kind == "text":
            raise ValueError("decision_rule 'majority' cannot count free text values")
        return self


# Sources and citations


class Citation(_Model):
    """Evidence reference: a source span, or a ledger event (for synthesis and reports)."""

    span_id: str | None = None
    event_id: str | None = None
    quote: str = Field(default="", max_length=600)
    status: CitationStatus = "not_checked"


class Locator(_Model):
    """Where a span sits in its source.

    PDF spans use ``page`` and ``bbox``. Markdown and text spans use character
    ranges. LaTeX spans use ``file`` with a line range. ``section_path`` is the
    heading trail for every format.
    """

    page: int | None = Field(default=None, ge=1)
    bbox: tuple[float, float, float, float] | None = None
    section_path: list[str] = []
    char_start: int | None = Field(default=None, ge=0)
    char_end: int | None = Field(default=None, ge=0)
    file: str | None = None
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)


class Span(_Model):
    """An addressable segment of a source, the unit of citation."""

    source_id: str
    span_id: str
    seq: int = Field(ge=0)
    kind: str
    locator: Locator = Field(default_factory=Locator)
    text: str


class OutlineEntry(_Model):
    span_id: str
    title: str
    depth: int = Field(default=1, ge=1)


class SourceSummary(_Model):
    """A compact description of a source for casting and prompts."""

    source_id: str
    title: str
    kind: SourceKind
    outline: list[OutlineEntry] = []
    keywords: list[str] = []
    span_count: int = Field(default=0, ge=0)
    char_count: int = Field(default=0, ge=0)


# Participants


class InferenceParams(_Model):
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int = Field(default=4096, ge=1)
    reasoning_effort: str | None = None
    extra_body: dict[str, Any] = {}


class ParticipantSpec(_Model):
    """An AI or human panel member. ``model`` is required for AI participants."""

    participant_id: str = Field(pattern=_ID)
    kind: ParticipantKind
    role: str
    persona: str = ""
    model: str | None = None
    inference: InferenceParams = Field(default_factory=InferenceParams)
    tools: list[str] = []
    capabilities: set[Capability]
    tags: dict[str, str] = {}

    @field_validator("participant_id")
    @classmethod
    def _not_reserved(cls, value: str) -> str:
        if value in RESERVED_PARTICIPANT_IDS:
            raise ValueError(f"participant_id {value!r} is reserved for the kernel")
        return value

    @model_validator(mode="after")
    def _ai_has_model(self) -> Self:
        if self.kind == "ai" and not self.model:
            raise ValueError(f"AI participant {self.participant_id!r} needs a model")
        return self


# Protocol, budget, usage


class ProtocolSpec(_Model):
    """A protocol by registry name plus its parameters.

    ``params`` is validated later by the named protocol's ``Params`` model.
    Composite protocols nest child specs inside ``params``. For example a
    sequence is ``{"name": "sequence", "params": {"phases": [{"name":
    "independent", "params": {}}, {"name": "synthesize", "params": {...}}]}}``.
    Nested ``ProtocolSpec`` objects are accepted and stored as plain dicts, so
    both spellings hash the same.
    """

    name: str = Field(pattern=_NAME)
    params: dict[str, Any] = {}

    @field_validator("params")
    @classmethod
    def _plain_params(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _plain_dict(value)


class Budget(_Model):
    """Run limits (§12.2). ``None`` means unlimited."""

    max_turns: int | None = Field(default=None, ge=1)
    max_tokens: int | None = Field(default=None, ge=1)
    max_cost_usd: float | None = Field(default=None, ge=0)
    max_wall_seconds: float | None = Field(default=None, gt=0)
    max_attempts: int = Field(default=3, ge=1)
    max_tool_calls_per_turn: int = Field(default=6, ge=0)
    max_concurrency: int = Field(default=4, ge=1)


class Usage(_Model):
    """Accumulated resource use of a run, a participant or a phase."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    wall_seconds: float = 0.0
    turns: int = 0

    def plus(self, other: Usage) -> Usage:
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            reasoning_tokens=self.reasoning_tokens + other.reasoning_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
            cost_usd=self.cost_usd + other.cost_usd,
            wall_seconds=self.wall_seconds + other.wall_seconds,
            turns=self.turns + other.turns,
        )


# Run spec


class RunSpec(_Model):
    """The immutable definition of one deliberation.

    ``llm_cache`` of ``None`` defers to ``PROTONEO_LLM_CACHE``. ``lineup`` of
    ``None`` defers to ``PROTONEO_LINEUP``. ``sources`` holds source IDs.
    """

    workspace_id: str = "ws_local"
    app: str = Field(pattern=_NAME)
    title: str = ""
    sources: list[str] = []
    criteria: list[Criterion] = []
    participants: list[ParticipantSpec] = Field(min_length=1)
    protocol: ProtocolSpec
    policy: str = Field(min_length=1)
    policy_params: dict[str, Any] = {}
    budget: Budget = Field(default_factory=Budget)
    seed: int = 0
    llm_cache: LLMCacheMode | None = None
    lineup: str | None = None
    meta: dict[str, Any] = {}

    @model_validator(mode="before")
    @classmethod
    def _drop_retired_keys(cls, data: Any) -> Any:
        """Runs stored before D-34 carry a ``confidentiality`` key nothing reads."""
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k != "confidentiality"}
        return data

    @field_validator("policy_params", "meta")
    @classmethod
    def _plain_dicts(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _plain_dict(value)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _require_unique("participant_id", [p.participant_id for p in self.participants])
        _require_unique("criterion_id", [c.criterion_id for c in self.criteria])
        chair = [c.criterion_id for c in self.criteria if c.decision_rule == "chair"]
        if chair and not any(
            p.capabilities & {"synthesize", "adjudicate"} for p in self.participants
        ):
            raise ValueError(
                f"criteria {chair} use decision_rule 'chair' but no participant has "
                "the synthesize or adjudicate capability"
            )
        return self

    def spec_hash(self) -> str:
        """SHA-256 of the canonical JSON of this spec."""
        return sha256_hex(canonical_json(self))

    def participant(self, participant_id: str) -> ParticipantSpec:
        for p in self.participants:
            if p.participant_id == participant_id:
                return p
        raise NotFound(f"participant {participant_id!r} is not in this spec")

    def criterion(self, criterion_id: str) -> Criterion:
        for c in self.criteria:
            if c.criterion_id == criterion_id:
                return c
        raise NotFound(f"criterion {criterion_id!r} is not in this spec")


def _require_unique(field: str, values: list[str]) -> None:
    dupes = sorted(v for v, n in Counter(values).items() if n > 1)
    if dupes:
        raise ValueError(f"duplicate {field}: {dupes}")
