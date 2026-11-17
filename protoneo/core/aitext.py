"""The AI-text hint of a source: a note for the human reader, never an assessment input.

It reports two things apart. The style-pattern signal says how strongly the prose carries
patterns common in model output; it is not a calibrated probability of AI authorship and
not a share of AI-written words. The declared assistance is what the writers state about
AI use; a declared editing aid is not evidence about the research. It also lists which
sections and passages carry the patterns. No score, ledger event or panel prompt reads it.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AiTextBand = Literal["ai_stated", "ai_typical", "mixed", "human_typical"]
"""The style-pattern band. ``ai_stated`` is kept so earlier stored reports still load; a
current report sets the band from style alone and reports declarations in ``disclosure``."""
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
    """The style-pattern signal of this section alone (0 to 100, not an authorship
    probability); ``None`` when it is too short to say."""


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
    """The style-pattern signal, 0 to 100. Not a calibrated probability of AI authorship
    and not a share of AI-written words. A declaration never raises it."""
    confidence: AiTextConfidence
    """How far the style-pattern signal can be trusted: prose length and agreement across
    pattern families and sections. It says nothing about declarations."""
    band: AiTextBand
    basis: Literal["statement", "style"]
    """``style`` in a current report. ``statement`` appears only in earlier stored reports,
    where a declaration of AI help with the text replaced the style signal."""
    summary: str
    words: int
    """Words of prose measured: front matter, references and AI-use statements excluded."""
    style_likelihood: int = Field(ge=0, le=100)
    """The style-pattern signal; equal to ``likelihood`` in a current report."""
    style_ceiling: int
    """The highest value the style-pattern signal can reach."""
    disclosure: AiUseDisclosure
    signals: list[AiTextSignal] = []
    sections_measured: int = 0
    sections_recurring: int = 0
    """Measured sections where the patterns are model-typical on their own."""
    sections: list[AiTextSection] = []
    passages: list[AiTextPassage] = []
    limits: list[str] = []
