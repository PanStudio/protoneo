"""The AI-text estimate of a source: a hint for the human reader, never an assessment input.

It says how likely it is that a model generated or substantially edited the prose, what
the writers state about AI use, and which sections and passages carry the patterns. No
score, ledger event or panel prompt reads it.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AiTextBand = Literal["ai_stated", "ai_typical", "mixed", "human_typical"]
AiTextConfidence = Literal["low", "medium", "high"]
AiUseScope = Literal["text", "code", "method"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AiTextSignal(_Model):
    """One family of AI-typical patterns, measured over the whole text."""

    name: str
    label: str
    value: float
    unit: str
    strength: float = Field(ge=0, le=1)
    """0 at typical human academic prose, 1 at typical model prose."""
    examples: list[str] = []
    """The instances that recur most, with their counts."""


class AiUseStatement(_Model):
    """A sentence where the writers say they did, or did not, use AI."""

    span_id: str
    quote: str
    page: int | None = None
    scopes: list[AiUseScope] = []
    vendors: list[str] = []
    denies: bool = False


class AiUseDisclosure(_Model):
    disclosed: bool
    """The writers state they used AI for the text, code or method."""
    denied: bool = False
    scopes: list[AiUseScope] = []
    vendors: list[str] = []
    """The AI vendors the writers name: what they already shared their work with."""
    statements: list[AiUseStatement] = []


class AiTextSection(_Model):
    title: str
    span_id: str
    """The section's first prose span, to open it."""
    page: int | None = None
    words: int
    likelihood: int | None = None
    """The style likelihood of this section alone; ``None`` when it is too short to say."""


class AiTextPassage(_Model):
    """A prose span dense in AI-typical patterns."""

    span_id: str
    page: int | None = None
    density: float
    """Pattern instances per 100 words."""
    markers: list[str]


class AiTextReport(_Model):
    version: str
    source_id: str | None = None
    """``None`` for text analyzed without a stored source."""
    likelihood: int = Field(ge=0, le=100)
    confidence: AiTextConfidence
    band: AiTextBand
    basis: Literal["statement", "style"]
    """A statement that AI assisted the text decides the estimate; otherwise style does."""
    summary: str
    words: int
    """Words of prose measured: front matter, references and AI-use statements excluded."""
    style_likelihood: int = Field(ge=0, le=100)
    style_ceiling: int
    """The highest likelihood style evidence alone can give."""
    disclosure: AiUseDisclosure
    signals: list[AiTextSignal] = []
    sections_measured: int = 0
    sections_recurring: int = 0
    """Measured sections where the patterns are model-typical on their own."""
    sections: list[AiTextSection] = []
    passages: list[AiTextPassage] = []
    limits: list[str] = []
