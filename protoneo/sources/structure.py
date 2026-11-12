"""A source's structure from its spans alone: outline, objects and references (D-30).

``build_structure`` is a pure function: no model calls, no network and no stored
state, so a source parsed before this existed gets its structure on read. Captions
are paired with the nearest object of their kind, preferring the same page. PDF
layouts often print a table's label and title as separate spans of varying kinds,
so a label-only span takes the title that follows it as its caption.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from protoneo.core.spec import Span
from protoneo.core.structure import (
    HeadingEntry,
    ObjectEntry,
    ObjectKind,
    ObjectStatus,
    SourceStructure,
)
from protoneo.sources.segment import EQUATION_PLACEHOLDER, FIGURE_DESCRIBED, heading_title
from protoneo.sources.structure_refs import build_references, in_references

__all__ = ["build_structure"]

_FIGURE_NO = r"\d+(?:\.\d+)*"
_TABLE_NO = r"[IVXLC]+|\d+(?:\.\d+)*"
_CAPTIONS: dict[ObjectKind, re.Pattern[str]] = {
    "figure": re.compile(
        rf"^(?:Fig(?:ure)?\.?|FIG(?:URE)?\.?)\s*({_FIGURE_NO})\s*(?:\([a-z]\))?\s*([:.|–—-]?)"
    ),
    "table": re.compile(rf"^(?:Table|TABLE|Tab\.)\s+({_TABLE_NO})\b\s*([:.|–—-]?)"),
}
_MENTIONS: dict[ObjectKind, re.Pattern[str]] = {
    "figure": re.compile(
        rf"\b(?:Figs?\.?|FIGS?\.?|Figures?|FIGURES?|figures?|figs?\.)\s*"
        rf"((?:{_FIGURE_NO})[a-z]?(?:\s*(?:,|and|&)\s*(?:{_FIGURE_NO})[a-z]?)*)"
    ),
    "table": re.compile(
        rf"\b(?:Tables?|TABLES?|tables?|Tabs?\.)\s+"
        rf"((?:{_TABLE_NO})\b(?:\s*(?:,|and|&)\s*(?:{_TABLE_NO})\b)*)"
    ),
    "equation": re.compile(
        r"\b(?:Eqs?\.?|Equations?|equations?)\s*"
        r"(\(?\d+[a-z]?\)?(?:\s*(?:,|and|&)\s*\(?\d+[a-z]?\)?)*)"
    ),
}
_NUMBER_IN_MENTION: dict[ObjectKind, re.Pattern[str]] = {
    "figure": re.compile(rf"{_FIGURE_NO}"),
    "table": re.compile(_TABLE_NO),
    "equation": re.compile(r"\d+[a-z]?"),
}
_EQUATION_NUMBER = re.compile(r"(?:\((\d+[a-z]?)\)|\\tag\{(\d+[a-z]?)\})$")
_EQUATION_TAIL = re.compile(r"(?:\s|\$|\\\]|\\\))+$")
_LABEL_PREFIX: dict[ObjectKind, str] = {"figure": "Fig.", "table": "Table"}
_OBJECT_KINDS: dict[str, ObjectKind] = {"figure": "figure", "table": "table"}
_CAPTION_KINDS = frozenset({"caption", "heading", "paragraph"})
_MAX_PAGE_GAP = 1


@dataclass(frozen=True)
class _Caption:
    kind: ObjectKind
    number: str
    span: Span
    text: str
    title_span: Span | None = None

    @property
    def span_ids(self) -> set[str]:
        title = {self.title_span.span_id} if self.title_span else set()
        return {self.span.span_id} | title


def _span_text(span: Span) -> str:
    return heading_title(span.text) if span.kind == "heading" else span.text.strip()


def _is_shouting(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) > 0.6


def _title_after(index: int, spans: Sequence[Span]) -> Span | None:
    """The span holding a label-only caption's title, if the next span looks like one."""
    if index + 1 >= len(spans):
        return None
    after = spans[index + 1]
    if after.locator.page != spans[index].locator.page:
        return None
    is_title = after.kind == "caption" or (after.kind == "paragraph" and _is_shouting(after.text))
    return after if is_title else None


def _caption_at(index: int, spans: Sequence[Span]) -> _Caption | None:
    span = spans[index]
    if span.kind not in _CAPTION_KINDS:
        return None
    text = _span_text(span)
    for kind, pattern in _CAPTIONS.items():
        match = pattern.match(text)
        if match is None:
            continue
        label_only = match.end() == len(text)
        # Body text often opens with "Figure 3 shows"; only a delimiter or a bare label
        # makes a heading or a paragraph a caption.
        if span.kind != "caption" and not (label_only or match.group(2)):
            continue
        title = _title_after(index, spans) if label_only else None
        full = f"{text}. {title.text.strip()}" if title else text
        return _Caption(kind, match.group(1), span, full, title)
    return None


def _find_captions(spans: Sequence[Span]) -> list[_Caption]:
    captions: list[_Caption] = []
    taken: set[str] = set()
    for index, span in enumerate(spans):
        if span.span_id in taken:
            continue
        caption = _caption_at(index, spans)
        if caption is not None:
            captions.append(caption)
            taken |= caption.span_ids
    return captions


def _page_gap(a: Span, b: Span) -> int:
    if a.locator.page is None or b.locator.page is None:
        return 0
    return abs(a.locator.page - b.locator.page)


def _pair(captions: Sequence[_Caption], objects: Sequence[Span]) -> dict[str, _Caption]:
    """Object span id to its caption: closest pairs first, same page before any other."""
    candidates = sorted(
        (
            (_page_gap(c.span, o), abs(c.span.seq - o.seq), c.span.seq, o.seq, i, j)
            for i, c in enumerate(captions)
            for j, o in enumerate(objects)
            if _page_gap(c.span, o) <= _MAX_PAGE_GAP
        ),
    )
    paired: dict[str, _Caption] = {}
    used: set[int] = set()
    for *_, i, j in candidates:
        if i in used or objects[j].span_id in paired:
            continue
        paired[objects[j].span_id] = captions[i]
        used.add(i)
    return paired


def _equation_number(text: str) -> str | None:
    match = _EQUATION_NUMBER.search(_EQUATION_TAIL.sub("", text))
    return (match.group(1) or match.group(2)) if match else None


def _label(kind: ObjectKind, number: str | None, page: int | None) -> str:
    if number is None:
        where = f" on page {page}" if page is not None else ""
        return f"{kind.capitalize()}{where}"
    return f"Eq. ({number})" if kind == "equation" else f"{_LABEL_PREFIX[kind]} {number}"


def _status(kind: ObjectKind, span: Span | None) -> ObjectStatus:
    if kind == "table":
        return "parsed"
    text = span.text if span is not None else ""
    if kind == "figure":
        return "described" if text.startswith(FIGURE_DESCRIBED) else "not_described"
    return "not_decoded" if span is None or text.strip() == EQUATION_PLACEHOLDER else "decoded"


def _mention_index(spans: Iterable[Span]) -> dict[tuple[ObjectKind, str], list[str]]:
    """Which spans name each printed label. A machine description is not a mention."""
    index: dict[tuple[ObjectKind, str], list[str]] = {}
    for span in spans:
        if span.kind == "figure":
            continue
        for kind, pattern in _MENTIONS.items():
            for match in pattern.finditer(span.text):
                for number in _NUMBER_IN_MENTION[kind].findall(match.group(1)):
                    found = index.setdefault((kind, number), [])
                    if span.span_id not in found:
                        found.append(span.span_id)
    return index


class _ObjectBuilder:
    def __init__(self, body: Sequence[Span], crops: Collection[str]) -> None:
        self.crops = crops
        self.mentions = _mention_index(body)

    def entry(
        self,
        kind: ObjectKind,
        span: Span | None,
        caption: _Caption | None,
        number: str | None,
    ) -> tuple[int, ObjectEntry]:
        anchor = span or (caption.span if caption else None)
        assert anchor is not None
        own = caption.span_ids if caption else set()
        own |= {span.span_id} if span else set()
        named = self.mentions.get((kind, number), []) if number else []
        seqs = [s.seq for s in (span, caption.span if caption else None) if s is not None]
        return min(seqs), ObjectEntry(
            kind=kind,
            span_id=span.span_id if span else None,
            number=number,
            label=_label(kind, number, anchor.locator.page),
            caption_span_id=caption.span.span_id if caption else None,
            caption_span_ids=(
                [caption.span.span_id]
                + ([caption.title_span.span_id] if caption.title_span else [])
                if caption else []
            ),
            caption=caption.text if caption else "",
            page=anchor.locator.page,
            bbox=anchor.locator.bbox,
            status=_status(kind, span),
            has_crop=span is not None and span.span_id in self.crops,
            mentions=[m for m in named if m not in own],
        )


def _objects(body: Sequence[Span], crops: Collection[str]) -> tuple[list[ObjectEntry], set[str]]:
    """The objects in reading order, and the heading spans that were really captions."""
    builder = _ObjectBuilder(body, crops)
    captions = _find_captions(body)
    found: list[tuple[int, ObjectEntry]] = []
    for span_kind, kind in _OBJECT_KINDS.items():
        own = [c for c in captions if c.kind == kind]
        spans = [s for s in body if s.kind == span_kind]
        paired = _pair(own, spans)
        for span in spans:
            caption = paired.get(span.span_id)
            found.append(builder.entry(kind, span, caption, caption.number if caption else None))
        matched = {id(c) for c in paired.values()}
        found += [builder.entry(kind, None, c, c.number) for c in own if id(c) not in matched]
    for span in body:
        if span.kind == "equation":
            found.append(builder.entry("equation", span, None, _equation_number(span.text)))
    found.sort(key=lambda item: item[0])
    return [entry for _, entry in found], {
        c.span.span_id for c in captions if c.span.kind == "heading"
    }


_ROMAN_HEAD = re.compile(r"^([IVXLC]+)\.\s")
_LETTER_HEAD = re.compile(r"^[A-Z]\.\s")
_PAREN_HEAD = re.compile(r"^\d+\)\s")
_DOTTED_HEAD = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+\S")
_ROMAN_VALUE = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _roman(numeral: str) -> int:
    values = [_ROMAN_VALUE[c] for c in numeral]
    return sum(-v if v < nxt else v for v, nxt in zip(values, [*values[1:], 0], strict=True))


def _depths(headings: Sequence[Span]) -> list[int]:
    """Outline depth per heading.

    PDF parsers guess heading levels from font sizes and get them inconsistent within
    one document, so a numbered heading takes its depth from its number: ``IV.`` or
    ``2`` opens a section, ``A.`` or ``2.1`` a subsection, ``1)`` one below. A single
    letter that is also the next roman numeral (``V.`` after ``IV.``) is a section.
    An unnumbered heading in capitals in a numbered document is a section, such as
    the references; any other keeps the parser's depth, at most one below the last.
    """
    out: list[int] = []
    top, last = 0, 0
    numbered = any(
        _ROMAN_HEAD.match(t) or _DOTTED_HEAD.match(t)
        for t in (heading_title(s.text) for s in headings)
    )
    for span in headings:
        title = heading_title(span.text)
        parsed = max(1, len(span.locator.section_path))
        roman = _ROMAN_HEAD.match(title)
        dotted = _DOTTED_HEAD.match(title)
        if roman and (len(roman.group(1)) > 1 or _roman(roman.group(1)) == top + 1):
            top, depth = _roman(roman.group(1)), 1
        elif _LETTER_HEAD.match(title):
            depth = 2
        elif _PAREN_HEAD.match(title):
            depth = 3
        elif dotted:
            depth = dotted.group(1).count(".") + 1
        elif numbered and title.isupper():
            depth = 1
        else:
            depth = min(parsed, last + 1)
        out.append(depth)
        last = depth
    return out


def build_structure(
    source_id: str, spans: Iterable[Span], crops: Collection[str] = ()
) -> SourceStructure:
    """The structure of a source. ``crops`` holds the span ids that have a stored crop."""
    ordered = sorted(spans, key=lambda s: s.seq)
    body = [s for s in ordered if not in_references(s)]
    objects, caption_headings = _objects(body, crops)
    headings = [s for s in ordered if s.kind == "heading" and s.span_id not in caption_headings]
    outline = [
        HeadingEntry(span_id=s.span_id, title=heading_title(s.text), depth=d, page=s.locator.page)
        for s, d in zip(headings, _depths(headings), strict=True)
    ]
    references, dangling = build_references(ordered)
    return SourceStructure(
        source_id=source_id, outline=outline, objects=objects, references=references,
        dangling_markers=dangling,
    )  # fmt: skip
