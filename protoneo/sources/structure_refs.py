"""The reference list of a source, parsed, linked to its markers and flagged (D-30).

Entries come from the spans under a references or bibliography heading, or from
``reference`` spans (LaTeX). A list item is one entry unless the parser broke it
across a page or column; a paragraph may hold several numbered entries. Parsers
often strip the printed ``[n]`` from list items, so an entry with no marker takes
the number after the previous entry's. A list item that starts in lower case
continues the latest unfinished entry; an entry the parser read between the two
halves sits in a later row of the page, before the entry beside it there.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from protoneo.core.spec import Span
from protoneo.core.structure import DanglingMarker, ReferenceEntry, ReferenceFlag
from protoneo.sources.segment import heading_title

__all__ = ["build_references", "in_references", "reference_markers"]

_REF_HEADING = re.compile(
    r"^\s*(?:[\dIVXivx]+\.?\s+)?(?:references|bibliography|works cited|literature cited)\s*$",
    re.I,
)
_SKIP_KINDS = frozenset({"heading", "footnote", "caption", "table", "figure", "equation", "code"})
_NOT_ENTRY = re.compile(r"^\s*(?:copyright|©|\d+\s)", re.I)
_FINISHED = re.compile(r"[.)\]]\s*$|/\S*$|\.\w+$")
_STARTS_LIKE_ENTRY = re.compile(
    r"^\s*(?:-{2,}|—|\[\d+\]|\d+\.|[A-Z][\w'`´¨-]*[,.]|[A-Z]\.\s?[A-Z])"
)
_CONTINUES = re.compile(r"^\s*[a-z]")
_COLUMN_GAP = 50.0
_ROW_SLACK = 4.0
_NUMBERED = re.compile(r"\n(?=\s*\[\d+\]\s)")
_ENTRY_NUMBER = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})[.)])\s*")
_MIN_ENTRY_CHARS = 20
_UNPARSED_CHARS = 40

_DOI = re.compile(r"\b10\.\d{4,9}/[^\s,;]+")
# A line break inside a URL leaves a space after a separator; the next piece starts lowercase.
_URL = re.compile(r"(?:https?:\s*//|\bwww\.)(?:\S|(?<=[/._-])\s(?=[a-z0-9]))+", re.I)
_ARXIV = re.compile(r"\barxiv:\s*(\d{4}\.\d{4,5})", re.I)
_ACCESSED = re.compile(r"\b(?:accessed|retrieved)\b:?\s*(?:on\s+)?[\w\s,-]{0,24}", re.I)
_YEAR_IN_PARENS = re.compile(r"\(((?:19|20)\d{2})\b")
_YEAR = re.compile(r"\b((?:19|20)\d{2})\b")
_ET_AL = re.compile(r"\bet\s+al\b", re.I)
_URL_TAIL = ".,;)]"

_NUMBERS = r"\d{1,3}(?:\s*[,;–—-]\s*\d{1,3})*"
_MARKER = re.compile(rf"(?<!\w)(?:\[(\d{{1,3}})\]\s*[–—-]\s*\[(\d{{1,3}})\]|\[({_NUMBERS})\])")
_NO_MARKERS_IN = frozenset({"figure", "equation", "code", "heading"})
_MAX_RANGE = 100


def in_references(span: Span) -> bool:
    if span.kind == "reference":
        return True
    if span.kind == "heading" and _REF_HEADING.match(heading_title(span.text)):
        return True
    return any(_REF_HEADING.match(title) for title in span.locator.section_path)


@dataclass(frozen=True)
class _Raw:
    span_id: str
    text: str
    number: int | None
    span_ids: tuple[str, ...]
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None


def _piece(span: Span, text: str) -> _Raw:
    page, bbox = span.locator.page, span.locator.bbox
    match = _ENTRY_NUMBER.match(text)
    if match is None:
        return _Raw(span.span_id, text.strip(), None, (span.span_id,), page, bbox)
    number = int(match.group(1) or match.group(2))
    return _Raw(span.span_id, text[match.end() :].strip(), number, (span.span_id,), page, bbox)


def _extend(raw: _Raw, span: Span, text: str) -> _Raw:
    return replace(raw, text=f"{raw.text} {text}", span_ids=(*raw.span_ids, span.span_id))


def _depth(bbox: tuple[float, float, float, float]) -> float:
    """How far down the page a box starts, whichever corner its origin is."""
    left, top, right, bottom = bbox
    return top if top <= bottom else -top


def _beside(stray: _Raw, later: Sequence[_Raw]) -> int | None:
    """The index in ``later`` of the first entry in another column of the stray's row or below."""
    if stray.bbox is None or stray.number is not None:
        return None
    depth = _depth(stray.bbox)
    for index, item in enumerate(later):
        if item.page != stray.page or item.bbox is None:
            continue
        across = abs(item.bbox[0] - stray.bbox[0]) > _COLUMN_GAP
        if across and _depth(item.bbox) >= depth - _ROW_SLACK:
            return index
    return None


def _reorder(out: list[_Raw], strays: list[str]) -> list[_Raw]:
    """Move each stray before the entry beside it; one with none stays where it was read."""
    for span_id in strays:
        at = next(i for i, item in enumerate(out) if item.span_id == span_id)
        stray, rest = out[at], out[at + 1 :]
        index = _beside(stray, rest)
        if index is not None:
            out = [*out[:at], *rest[:index], stray, *rest[index:]]
    return out


def _raw_entries(spans: Iterable[Span]) -> list[_Raw]:
    out: list[_Raw] = []
    strays: list[str] = []
    last_kind, last_page = "", None
    for span in spans:
        text = span.text.strip()
        if span.kind in _SKIP_KINDS or _NOT_ENTRY.match(text):
            continue
        if len(text) < _MIN_ENTRY_CHARS and not _ENTRY_NUMBER.match(text):
            continue
        moved = span.kind != last_kind or span.locator.page != last_page
        broken = bool(out) and moved and not _FINISHED.search(out[-1].text)
        last_kind, last_page = span.kind, span.locator.page
        loose = span.kind not in ("list", "reference")
        if out and not _ENTRY_NUMBER.match(text) and (
            broken or (loose and not _STARTS_LIKE_ENTRY.match(text))
        ):
            out[-1] = _extend(out[-1], span, text)
            continue
        if _CONTINUES.match(text):
            back = next(
                (i for i in (-1, -2) if len(out) >= -i and not _FINISHED.search(out[i].text)),
                None,
            )
            if back is not None:
                out[back] = _extend(out[back], span, text)
                if back == -2:
                    strays.append(out[-1].span_id)
                continue
        for piece in _NUMBERED.split(text) if loose else [text]:
            raw = _piece(span, piece)
            plausible = not loose or raw.number or _YEAR.search(piece) or _ET_AL.search(piece)
            if plausible and raw.text:
                out.append(raw)
    return _reorder(out, strays)


def _doi(text: str) -> str | None:
    match = _DOI.search(text)
    return match.group(0).rstrip(_URL_TAIL) if match else None


def _url(text: str) -> str | None:
    match = _URL.search(text)
    if match is not None:
        return re.sub(r"\s+", "", match.group(0)).rstrip(_URL_TAIL)
    arxiv = _ARXIV.search(text)
    return f"https://arxiv.org/abs/{arxiv.group(1)}" if arxiv else None


def _year(text: str) -> int | None:
    """The publication year. Identifiers and access dates hold year-like digits, so drop them."""
    rest = _ARXIV.sub(" ", _URL.sub(" ", _DOI.sub(" ", text)))
    rest = _ACCESSED.sub(" ", rest)
    parens = _YEAR_IN_PARENS.search(rest)
    if parens:
        return int(parens.group(1))
    years = _YEAR.findall(rest)
    return int(years[-1]) if years else None


def _flags(text: str, year: int | None, doi: str | None, url: str | None) -> list[ReferenceFlag]:
    flags: list[ReferenceFlag] = []
    if doi is None and url is None:
        flags.append("no_identifier")
    if year is None:
        flags.append("no_year")
    if year is None and doi is None and url is None and len(text) < _UNPARSED_CHARS:
        flags.append("unparsed")
    return flags


def _marker_numbers(match: re.Match[str]) -> list[int]:
    if match.group(1) is not None:
        parts = [f"{match.group(1)}-{match.group(2)}"]
    else:
        parts = re.split(r"[,;]", match.group(3))
    numbers: list[int] = []
    for part in parts:
        ends = [int(n) for n in re.findall(r"\d+", part)]
        low, high = ends[0], ends[-1]
        if high < low or high - low > _MAX_RANGE:
            continue
        numbers += range(low, high + 1)
    return [n for n in numbers if n > 0]


def _markers(spans: Iterable[Span]) -> list[tuple[str, int]]:
    """``(span_id, number)`` once for each number a body span cites."""
    seen: dict[tuple[str, int], None] = {}
    for span in spans:
        if span.kind in _NO_MARKERS_IN:
            continue
        for match in _MARKER.finditer(span.text):
            for number in _marker_numbers(match):
                seen[(span.span_id, number)] = None
    return list(seen)


def reference_markers(text: str, number: int) -> list[tuple[int, int]]:
    """Exact ranges of numeric citation markers containing ``number``."""
    return [(m.start(), m.end()) for m in _MARKER.finditer(text) if number in _marker_numbers(m)]


def build_references(
    ordered: Sequence[Span],
) -> tuple[list[ReferenceEntry], list[DanglingMarker]]:
    """The entries with their ``cited_by`` and flags, and the markers that resolve to none."""
    raw = _raw_entries(s for s in ordered if in_references(s))
    markers = _markers(s for s in ordered if not in_references(s))
    numbered: list[tuple[int, _Raw]] = []
    previous = 0
    for item in raw:
        previous = item.number if item.number is not None else previous + 1
        numbered.append((previous, item))
    cited: dict[int, list[str]] = {}
    for span_id, number in markers:
        cited.setdefault(number, []).append(span_id)
    entries = []
    for number, item in numbered:
        doi, url, year = _doi(item.text), _url(item.text), _year(item.text)
        flags = _flags(item.text, year, doi, url)
        if markers and number not in cited:
            flags.append("never_cited")
        entries.append(
            ReferenceEntry(
                span_id=item.span_id, number=number, text=item.text, year=year, doi=doi, url=url,
                span_ids=list(item.span_ids), number_inferred=item.number is None,
                cited_by=cited.get(number, []), flags=flags,
            )
        )  # fmt: skip
    known = {number for number, _ in numbered}
    dangling = [
        DanglingMarker(span_id=span_id, marker=f"[{number}]")
        for span_id, number in markers
        if number not in known
    ]
    return entries, dangling
