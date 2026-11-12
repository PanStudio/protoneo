"""Extractive reading aids with inspectable provenance, never inferred definitions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.structure import HeadingEntry, ObjectEntry, ReferenceEntry

AidKind = Literal["notation", "glossary", "sections", "objects", "references"]


class AidModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AidCitation(AidModel):
    """Offsets address the stored span verbatim. Status checks text, not its interpretation."""

    span_id: str
    quote: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    status: Literal["verified", "unverified"]
    origin: Literal["source", "machine_description"]
    page: int | None = None


class DefinitionAid(AidModel):
    term: str
    meaning: str
    kind: Literal["notation", "definition", "abbreviation"]
    citation: AidCitation
    interpretation: Literal["extractive"] = "extractive"


class SectionAid(AidModel):
    heading: HeadingEntry
    citation: AidCitation
    excerpt: AidCitation | None = None
    """The section's first complete sentence, not a generated summary."""
    body_span_count: int


class ObjectAid(AidModel):
    object: ObjectEntry
    content: list[AidCitation] = []
    caption: list[AidCitation] = []
    association: Literal["heuristic", "caption_only", "none"]
    """Proximity pairs a caption and object; quote matching cannot establish that link."""


class ReferenceAid(AidModel):
    reference: ReferenceEntry
    citations: list[AidCitation] = []
    mentions: list[AidCitation] = []
    resolution: Literal["explicit", "inferred", "ambiguous"]
    """Only unique, explicitly printed numeric markers count as resolved."""


class SourceAids(AidModel):
    source_id: str
    source_hash: str
    parsed_hash: str
    version: str
    notation: list[DefinitionAid] = []
    glossary: list[DefinitionAid] = []
    sections: list[SectionAid] = []
    objects: list[ObjectAid] = []
    references: list[ReferenceAid] = []
    limitations: list[str] = []


class AidsPage(SourceAids):
    totals: dict[str, int]
    offset: int
    limit: int
    next_offset: int | None = None
