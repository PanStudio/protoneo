"""What a source is made of, as anchored objects (D-30).

``SourceStructure`` is derived from a source's spans by a pure function
(``protoneo.sources.structure``), with no model calls and no network. Every
entry points at the spans it came from. A viewer builds its navigator from it.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

__all__ = [
    "DanglingMarker",
    "HeadingEntry",
    "ObjectEntry",
    "ObjectKind",
    "ObjectStatus",
    "ReferenceEntry",
    "ReferenceFlag",
    "SourceProgress",
    "SourceStructure",
]

ObjectKind = Literal["figure", "table", "equation"]
ObjectStatus = Literal["described", "not_described", "decoded", "not_decoded", "parsed"]
ReferenceFlag = Literal["no_identifier", "no_year", "never_cited", "unparsed"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SourceProgress(_Model):
    """How far the parse of a source in status ``parsing`` has come."""

    stage: Literal["parsing", "figures", "equations"]
    done: int = 0
    total: int = 0


class HeadingEntry(_Model):
    span_id: str
    title: str
    depth: int
    page: int | None = None


class ObjectEntry(_Model):
    """A figure, table or equation. ``span_id`` is None when only its caption was found
    (a source parsed before figures always got spans)."""

    kind: ObjectKind
    span_id: str | None = None
    number: str | None = None
    """As printed: ``3``, ``II``, ``4``."""
    label: str
    """For a person: ``Fig. 3``, ``Table II``, ``Eq. (4)``, or ``Figure on page 5``."""
    caption_span_id: str | None = None
    caption_span_ids: list[str] = []
    """Every stored span contributing to the caption, including a separately parsed title."""
    caption: str = ""
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    status: ObjectStatus
    has_crop: bool = False
    mentions: list[str] = []
    """Spans that refer to this object by its label."""


class ReferenceEntry(_Model):
    """One entry of the source's reference list. ``cited_by`` lists the spans whose markers
    resolve to it; ``flags`` name what a reader should check."""

    span_id: str
    span_ids: list[str] = []
    """Every stored span contributing to this entry, in order."""
    number: int | None = None
    number_inferred: bool = False
    """True when list position supplied a number absent from the stored text."""
    text: str
    year: int | None = None
    doi: str | None = None
    url: str | None = None
    cited_by: list[str] = []
    flags: list[ReferenceFlag] = []


class DanglingMarker(_Model):
    """A citation marker in the text that resolves to no entry of the reference list."""

    span_id: str
    marker: str


class SourceStructure(_Model):
    source_id: str
    outline: list[HeadingEntry] = []
    objects: list[ObjectEntry] = []
    references: list[ReferenceEntry] = []
    dangling_markers: list[DanglingMarker] = []
