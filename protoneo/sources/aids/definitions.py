"""High-precision definition patterns. A missing definition is not filled from memory."""

from __future__ import annotations

import re
from collections.abc import Sequence

from protoneo.core.aids import DefinitionAid
from protoneo.core.spec import Span
from protoneo.sources.aids.excerpts import citation, sentences
from protoneo.sources.structure_refs import in_references

_SYMBOL = r"(?:\$[^$\n]{1,40}\$|\\\([^\n]{1,40}?\\\)|[A-Za-z\u0370-\u03ff](?:[_^][A-Za-z0-9{}]+)?)"
_NOTATION = re.compile(
    rf"(?:\bwhere\s+|\blet\s+)(?P<term>{_SYMBOL})\s+"
    r"(?:is|be|denotes?|represents?)\s+(?P<meaning>[^;,]+)",
    re.I,
)
_DENOTES = re.compile(
    rf"(?<!\w)(?P<term>{_SYMBOL})\s+(?:denotes?|is defined as)\s+(?P<meaning>[^;,]+)"
)
_DEFINE = re.compile(
    r"\b(?:[Ww]e define|[Tt]he term)\s+(?P<term>[\w -]{1,60}?)\s+"
    r"(?:as|means|refers to)\s+(?P<meaning>[^;]+)"
)
_QUOTED = re.compile(
    r'(?P<term>"[^"\n]{1,60}"|\u201c[^\u201d\n]{1,60}\u201d|\*\*[^*\n]{1,60}\*\*)'
    r"\s+(?:means|is defined as|refers to)\s+(?P<meaning>[^;]+)"
)
_FORMULA = re.compile(rf"^(?:\[Equation\]\s*)?(?P<term>{_SYMBOL})\s*=\s*(?P<meaning>.+)")
# "(RDMA)", "(LLMs)", "(ModSim)": a capital first and at least two capitals in all.
_ACRONYM = re.compile(r"\((?P<short>[A-Z][A-Za-z0-9-]{1,11})\)")
_WORDS = re.compile(r"\S+")
_PARTS = re.compile(r"[^\W_]+")
_KINDS = frozenset({"paragraph", "list"})
_SHORT_KINDS = _KINDS | {"heading", "caption"}


def _entry(span: Span, match: re.Match[str], start: int, end: int, kind: str) -> DefinitionAid:
    return DefinitionAid(
        term=match.group("term").strip(),
        meaning=match.group("meaning").strip(),
        kind="notation" if kind == "notation" else "definition",
        citation=citation(span, start, end),
    )


def _expansion(text: str, short: str) -> int | None:
    """Align abbreviation characters right to left; its first letter begins a word."""
    letters = [c.casefold() for c in short if c.isalnum()]
    pos = len(text) - 1
    for index in range(len(letters) - 1, -1, -1):
        while pos >= 0:
            at_start = pos == 0 or not text[pos - 1].isalnum()
            if text[pos].casefold() == letters[index] and (index != 0 or at_start):
                break
            pos -= 1
        if pos < 0:
            return None
        if index:
            pos -= 1
    return pos


def _initials(text: str, short: str) -> int | None:
    """Where the last words begin whose initials spell the abbreviation, if any do."""
    letters = [c.casefold() for c in short if c.isalnum()]
    parts = list(_PARTS.finditer(text))[-len(letters) :]
    if len(parts) < len(letters):
        return None
    if any(p.group()[0].casefold() != c for p, c in zip(parts, letters, strict=True)):
        return None
    return parts[0].start()


def _expands(meaning: str, short: str) -> bool:
    """Two words, hyphenated or not, or one word clearly longer than "bandwidth (BW)"."""
    if len(_PARTS.findall(meaning)) >= 2:
        return True
    return len(meaning) >= len(short) + 3 and meaning.casefold() != short.casefold()


def _abbreviations(span: Span) -> list[DefinitionAid]:
    found = []
    for match in _ACRONYM.finditer(span.text):
        short = match.group("short")
        if sum(c.isupper() for c in short) < 2:
            continue
        before = span.text[: match.start()].rstrip()
        words = list(_WORDS.finditer(before))
        if not words:
            continue
        low = words[max(0, len(words) - min(len(short) + 5, 2 * len(short)))].start()
        candidate = before[low:]
        # "last level caches (LLC)": word initials first, else letters right to left.
        offset = _initials(candidate, short)
        if offset is None:
            offset = _expansion(candidate, short)
        if offset is None:
            continue
        start = low + offset
        # A hyphenated word is one word, so take all of it.
        while start > 1 and before[start - 1] in "-\u2010" and before[start - 2].isalnum():
            start -= 1
            while start > 0 and before[start - 1].isalnum():
                start -= 1
        meaning = before[start:]
        if any(c in meaning for c in ".!?;:()") or not _expands(meaning, short):
            continue
        found.append(
            DefinitionAid(
                term=short,
                meaning=meaning,
                kind="abbreviation",
                citation=citation(span, start, match.end()),
            )
        )
    return found


def definitions(spans: Sequence[Span]) -> tuple[list[DefinitionAid], list[DefinitionAid]]:
    notation: list[DefinitionAid] = []
    glossary: list[DefinitionAid] = []
    for span in spans:
        if in_references(span):
            continue
        if span.kind == "equation":
            formula = _FORMULA.match(span.text)
            if formula:
                notation.append(_entry(span, formula, 0, len(span.text), "notation"))
        if span.kind in _KINDS:
            for start, end in sentences(span.text):
                text = span.text[start:end]
                for pattern in (_NOTATION, _DENOTES, _DEFINE, _QUOTED):
                    for match in pattern.finditer(text):
                        if match.group("meaning").lstrip().lower().startswith("not "):
                            continue
                        target = notation if pattern in (_NOTATION, _DENOTES) else glossary
                        kind = "notation" if target is notation else "definition"
                        target.append(_entry(span, match, start, end, kind))
        if span.kind in _SHORT_KINDS:
            glossary.extend(_abbreviations(span))
    return _unique(notation), _unique(glossary)


def _unique(entries: list[DefinitionAid]) -> list[DefinitionAid]:
    """Keep distinct definitions of a reused symbol; collapse only identical extractions."""
    return list({(e.term, e.meaning, e.citation.span_id): e for e in entries}.values())
