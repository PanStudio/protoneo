"""Segmentation: parser output to ordered segments, and segments to spans (architecture §4).

Segmenters return ``Segment`` values that carry a kind, the cleaned text a
model will quote, and a partial locator (section path, and page and bbox when
Docling provenance exists). ``assemble`` numbers them into spans with IDs
``f"{source_id}:{seq:05d}"`` and builds the source's canonical Markdown: the
span texts joined by blank lines in seq order. Every span's ``char_start`` and
``char_end`` index into that Markdown, so ``markdown[start:end] == span.text``
for every source format.

Heading spans keep their ``#`` markers (one per depth level) and carry the
heading stack including themselves as ``section_path``. Every other span
carries the path of its enclosing headings.

Docling segments of pictures, tables and undecoded equations also carry a PNG
crop as bytes, so they cross the worker process boundary. A picture always
yields a span: its text is a placeholder until ``protoneo.sources.vision``
describes it (D-29).
"""

from __future__ import annotations

import io
import logging
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from protoneo.core.canonical import canonical_json
from protoneo.core.spec import Locator, Span
from protoneo.store import SpanRow

__all__ = [
    "EQUATION_DECODED",
    "EQUATION_PLACEHOLDER",
    "FIGURE_DESCRIBED",
    "FIGURE_PLACEHOLDER",
    "SPAN_KINDS",
    "SPAN_SEPARATOR",
    "Segment",
    "assemble",
    "bbox_coverage",
    "crops_by_span",
    "heading_title",
    "row_to_span",
    "segment_docling",
    "segment_markdown",
    "segment_text",
    "span_id",
    "span_to_row",
]

log = logging.getLogger(__name__)

SPAN_KINDS = frozenset(
    {
        "heading", "paragraph", "list", "table", "code", "equation", "caption", "footnote",
        "figure", "reference",
    }
)  # fmt: skip
SPAN_SEPARATOR = "\n\n"
FIGURE_PLACEHOLDER = "[Figure not described]"
FIGURE_DESCRIBED = "[Figure description]"
EQUATION_PLACEHOLDER = "[Equation not decoded]"
EQUATION_DECODED = "[Equation]"

_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LIST_RE = re.compile(r"^\s{0,3}(?:[-*+]|\d{1,3}[.)])\s+\S")
_TABLE_RE = re.compile(r"^\s*\|")
_CAPTION_RE = re.compile(r"^(?:Table|Tab\.|Figure|Fig\.|Listing|Algorithm)\s+[\dIVXLC]+[.:]", re.I)
_NUMBERED_RE = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+\S")
_LETTERED_RE = re.compile(r"^[A-Z]\.\s+\S")
_ROMAN_RE = re.compile(r"^([IVXLC]+)\.\s+\S")
_ROMAN_VALUE = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


@dataclass(frozen=True)
class Segment:
    """One span before it has an ID. ``locator`` omits character ranges."""

    kind: str
    text: str
    locator: Locator = field(default_factory=Locator)
    crop: bytes | None = field(default=None, repr=False)
    """The PNG of this object on its page, when the parser could cut one."""


def span_id(source_id: str, seq: int) -> str:
    return f"{source_id}:{seq:05d}"


def roman_value(numeral: str) -> int:
    values = [_ROMAN_VALUE[c] for c in numeral]
    return sum(-v if v < nxt else v for v, nxt in zip(values, [*values[1:], 0], strict=True))


def heading_title(text: str) -> str:
    """A heading span's text without its ``#`` markers."""
    match = _HEADING_RE.match(text.strip())
    return match.group(2) if match else text.strip()


class _Sections:
    """The heading stack while walking a document in reading order."""

    def __init__(self) -> None:
        self.stack: list[tuple[int, str]] = []
        self.roman = 0
        """The number of the last section numbered in roman."""

    def enter(self, depth: int, title: str) -> list[str]:
        while self.stack and self.stack[-1][0] >= depth:
            self.stack.pop()
        self.stack.append((depth, title))
        return self.path()

    def path(self) -> list[str]:
        return [title for _, title in self.stack]

    def lettered_depth(self) -> int:
        """Depth for an ``A. Name`` heading: a sibling of the previous one, else one level down."""
        if not self.stack:
            return 1
        depth, title = self.stack[-1]
        roman = _ROMAN_RE.match(title)
        section = roman is not None and roman_value(roman.group(1)) == self.roman
        return depth if _LETTERED_RE.match(title) and not section else min(6, depth + 1)


# Markdown


def _block_kind(line: str) -> str:
    if _HEADING_RE.match(line):
        return "heading"
    if _FENCE_RE.match(line):
        return "code"
    if line.strip().startswith("$$") or line.strip() == "\\[":
        return "equation"
    if _TABLE_RE.match(line):
        return "table"
    if _LIST_RE.match(line):
        return "list"
    return "paragraph"


def _take_fenced(lines: list[str], i: int, is_end: Callable[[str], bool]) -> int:
    """Index after a fenced block starting at ``i`` whose closing line satisfies ``is_end``."""
    j = i + 1
    while j < len(lines):
        if is_end(lines[j]):
            return j + 1
        j += 1
    return j


def _block_end(lines: list[str], i: int, kind: str) -> int:
    line = lines[i]
    if kind == "heading":
        return i + 1
    if kind == "code":
        fence = _FENCE_RE.match(line)
        marker = fence.group(1) if fence else "```"
        return _take_fenced(lines, i, lambda s: s.strip().startswith(marker))
    if kind == "equation":
        stripped = line.strip()
        if stripped.startswith("$$") and len(stripped) > 2 and stripped.endswith("$$"):
            return i + 1
        closer = "$$" if stripped.startswith("$$") else "\\]"
        return _take_fenced(lines, i, lambda s: s.strip().endswith(closer))
    j = i + 1
    while j < len(lines) and lines[j].strip():
        nxt = _block_kind(lines[j])
        if kind == "table" and nxt != "table":
            break
        if kind != "table" and nxt not in ("paragraph",):
            break
        j += 1
    return j


def _markdown_blocks(text: str) -> Iterator[tuple[str, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        kind = _block_kind(lines[i])
        end = _block_end(lines, i, kind)
        block = "\n".join(line.rstrip() for line in lines[i:end]).strip("\n")
        if kind == "paragraph" and _CAPTION_RE.match(block.strip()):
            kind = "caption"
        yield kind, block
        i = end


def segment_markdown(text: str) -> list[Segment]:
    """Heading, paragraph, list item, table, code, equation and caption segments."""
    sections = _Sections()
    out: list[Segment] = []
    for kind, block in _markdown_blocks(text):
        if kind == "heading":
            match = _HEADING_RE.match(block)
            depth, title = (len(match.group(1)), match.group(2)) if match else (1, block)
            path = sections.enter(depth, title)
        else:
            path = sections.path()
        out.append(Segment(kind=kind, text=block, locator=Locator(section_path=path)))
    return out


def segment_text(text: str) -> list[Segment]:
    """Plain text: one paragraph per blank-line separated block, no sections."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", normalized)
    out = []
    for block in blocks:
        cleaned = "\n".join(line.rstrip() for line in block.strip("\n").split("\n"))
        if cleaned.strip():
            out.append(Segment(kind="paragraph", text=cleaned))
    return out


# Docling

_DOCLING_KINDS = {
    "title": "heading",
    "section_header": "heading",
    "list_item": "list",
    "caption": "caption",
    "footnote": "footnote",
    "formula": "equation",
    "code": "code",
    "table": "table",
    "picture": "figure",
    "chart": "figure",
}


def _is_section_numeral(text: str, sections: _Sections) -> bool:
    """Whether a heading's number is the next roman section's: ``IV.``, or ``V.`` after it.

    A single letter that is also a numeral is a lettered subsection unless it is the
    next section's number and not the letter after the last subsection's (``I.`` after ``H.``).
    """
    roman = _ROMAN_RE.match(text)
    if not roman:
        return False
    numeral = roman.group(1)
    if len(numeral) == 1:
        last = sections.stack[-1][1] if sections.stack else ""
        follows = _LETTERED_RE.match(last) is not None and ord(last[0]) + 1 == ord(numeral)
        if follows or roman_value(numeral) != sections.roman + 1:
            return False
    sections.roman = roman_value(numeral)
    return True


def _heading_depth(text: str, level: int | None, label: str, sections: _Sections) -> int:
    """Docling reports most headers at level 1, so section numbering decides depth."""
    if label == "title":
        return 1
    numbered = _NUMBERED_RE.match(text)
    if numbered:
        return min(6, numbered.group(1).count(".") + 1)
    if _is_section_numeral(text, sections):
        return 1
    if _LETTERED_RE.match(text):
        return sections.lettered_depth()
    return max(1, min(6, level or 1))


def _provenance(item: Any, doc: Any) -> tuple[int | None, tuple[float, float, float, float] | None]:
    """Page number and top-left-origin bbox of the item's first provenance entry."""
    provs = getattr(item, "prov", None) or []
    if not provs:
        return None, None
    prov = provs[0]
    page_no = int(prov.page_no)
    bbox = getattr(prov, "bbox", None)
    if bbox is None:
        return page_no, None
    page = doc.pages.get(page_no) if hasattr(doc, "pages") else None
    if page is not None and getattr(page, "size", None) is not None:
        bbox = bbox.to_top_left_origin(page_height=page.size.height)
    box = (round(bbox.l, 2), round(bbox.t, 2), round(bbox.r, 2), round(bbox.b, 2))
    return page_no, box


def _docling_text(item: Any, doc: Any, kind: str) -> str:
    if kind == "table":
        return _table_markdown(item, doc)
    if kind == "figure":
        return FIGURE_PLACEHOLDER
    text = str(getattr(item, "text", "") or "").strip()
    if kind == "code" and text:
        return f"```\n{text}\n```"
    if kind == "equation" and not text:
        return EQUATION_PLACEHOLDER
    return text


def _table_markdown(item: Any, doc: Any) -> str:
    """The table as a pipe table. Its caption is a separate caption item, so drop it here."""
    text = str(item.export_to_markdown(doc)).strip()
    caption_fn = getattr(item, "caption_text", None)
    caption = str(caption_fn(doc) or "").strip() if callable(caption_fn) else ""
    if caption and text.startswith(caption):
        text = text[len(caption) :].strip()
    return text


def _crop_png(item: Any, doc: Any) -> bytes | None:
    """The item's crop as PNG bytes. A crop that cannot be cut must not fail the parse."""
    try:
        image = item.get_image(doc)
        if image is None:
            return None
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
    except Exception as exc:  # noqa: BLE001
        log.warning("no crop for a %s item: %s", getattr(item, "label", "?"), exc)
        return None


def _wants_crop(kind: str, text: str) -> bool:
    return kind in ("figure", "table") or (kind == "equation" and text == EQUATION_PLACEHOLDER)


@dataclass(frozen=True, eq=False)
class _Placed:
    item: Any
    label: str
    kind: str
    text: str
    page: int | None
    bbox: tuple[float, float, float, float] | None
    side: str | None
    """``left`` or ``right`` for a box within one column of its page, else None."""


def _side(bbox: tuple[float, float, float, float] | None, width: float | None) -> str | None:
    if bbox is None or not width:
        return None
    mid = width / 2
    if bbox[2] <= mid:
        return "left"
    return "right" if bbox[0] >= mid else None


def _page_width(doc: Any, page: int | None) -> float | None:
    pages = getattr(doc, "pages", None)
    size = getattr(pages.get(page), "size", None) if page is not None and pages else None
    return float(size.width) if size is not None else None


def _in_column_order(placed: list[_Placed]) -> list[_Placed]:
    """Each heading back above what its own column reads under it.

    Docling can set a narrow heading centred in a column after the text below it
    (IEEE's ``V. RESULTS`` after its ``A.``, ``B.`` and ``C.``), which then fall
    under the section before. Within one column a page reads down, so a heading
    goes back before the run just ahead of it that sits below it in its column.
    """
    out = list(placed)
    for heading in placed:
        if heading.kind != "heading" or heading.side is None or heading.bbox is None:
            continue
        bottom = heading.bbox[3]
        at = to = out.index(heading)
        while to > 0:
            prev = out[to - 1]
            same = prev.page == heading.page and prev.side == heading.side
            if not same or prev.bbox is None or prev.bbox[1] < bottom:
                break
            to -= 1
        if to < at:
            out.insert(to, out.pop(at))
    return out


def segment_docling(doc: Any) -> list[Segment]:
    """Segments from a DoclingDocument's body items in reading order."""
    placed: list[_Placed] = []
    for item, _level in doc.iterate_items():
        label = str(getattr(getattr(item, "label", None), "value", getattr(item, "label", "")))
        kind = _DOCLING_KINDS.get(label, "paragraph")
        text = _docling_text(item, doc, kind)
        if not text:
            continue
        page, bbox = _provenance(item, doc)
        side = _side(bbox, _page_width(doc, page))
        placed.append(_Placed(item, label, kind, text, page, bbox, side))
    sections = _Sections()
    out: list[Segment] = []
    for p in _in_column_order(placed):
        item, label, kind, text, page, bbox = p.item, p.label, p.kind, p.text, p.page, p.bbox
        crop = _crop_png(item, doc) if _wants_crop(kind, text) else None
        if kind == "heading":
            depth = _heading_depth(text, getattr(item, "level", None), label, sections)
            path = sections.enter(depth, text)
            text = f"{'#' * depth} {text}"
        else:
            path = sections.path()
        locator = Locator(page=page, bbox=bbox, section_path=path)
        out.append(Segment(kind=kind, text=text, locator=locator, crop=crop))
    return out


# Spans


def assemble(source_id: str, segments: Iterable[Segment]) -> tuple[list[Span], str]:
    """Number segments into spans and build the Markdown they concatenate to."""
    spans: list[Span] = []
    parts: list[str] = []
    offset = 0
    for seg in segments:
        if not seg.text.strip():
            continue
        if parts:
            offset += len(SPAN_SEPARATOR)
        seq = len(spans)
        locator = seg.locator.model_copy(
            update={"char_start": offset, "char_end": offset + len(seg.text)}
        )
        spans.append(
            Span(
                source_id=source_id,
                span_id=span_id(source_id, seq),
                seq=seq,
                kind=seg.kind,
                locator=locator,
                text=seg.text,
            )
        )
        parts.append(seg.text)
        offset += len(seg.text)
    return spans, SPAN_SEPARATOR.join(parts)


def crops_by_span(spans: Sequence[Span], segments: Iterable[Segment]) -> dict[str, bytes]:
    """The crops of ``spans``, which ``assemble`` built from ``segments``."""
    kept = [seg for seg in segments if seg.text.strip()]
    return {
        span.span_id: seg.crop
        for span, seg in zip(spans, kept, strict=True)
        if seg.crop is not None
    }


def bbox_coverage(spans: Iterable[Span]) -> float:
    """Spans with a bbox divided by all spans (T-2). Zero for an empty list."""
    items = list(spans)
    if not items:
        return 0.0
    return round(sum(1 for s in items if s.locator.bbox is not None) / len(items), 4)


def span_to_row(span: Span) -> SpanRow:
    locator = canonical_json(span.locator.model_dump(exclude_defaults=True))
    return SpanRow(
        source_id=span.source_id,
        span_id=span.span_id,
        seq=span.seq,
        kind=span.kind,
        locator=locator,
        text=span.text,
    )


def row_to_span(row: SpanRow) -> Span:
    return Span(
        source_id=row.source_id,
        span_id=row.span_id,
        seq=row.seq,
        kind=row.kind,
        locator=Locator.model_validate_json(row.locator or "{}"),
        text=row.text,
    )
