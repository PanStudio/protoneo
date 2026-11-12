"""Exact excerpts. Offsets and original typography survive every extraction."""

from __future__ import annotations

import re
from collections.abc import Iterator

from protoneo.core.aids import AidCitation
from protoneo.core.spec import Span
from protoneo.sources.segment import EQUATION_DECODED, FIGURE_DESCRIBED
from protoneo.sources.verify import verify_quote

_SENTENCE_END = re.compile(r'[.!?](?:["\u201d])?(?=\s+[A-Z]|\s*$)')
_ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|et al|Fig|Figs|Eq|Eqs|Sec|Dr|Mr|vs)\.$", re.I)


def citation(span: Span, start: int = 0, end: int | None = None) -> AidCitation:
    end = len(span.text) if end is None else end
    if not 0 <= start < end <= len(span.text):
        raise ValueError("an excerpt must select a nonempty range inside its span")
    quote = span.text[start:end]
    machine = span.text.startswith((FIGURE_DESCRIBED, EQUATION_DECODED))
    return AidCitation(
        span_id=span.span_id,
        quote=quote,
        start=start,
        end=end,
        status=verify_quote(quote, span),
        origin="machine_description" if machine else "source",
        page=span.locator.page,
    )


def excerpts(span: Span, limit: int = 600) -> list[AidCitation]:
    """Losslessly split a long span into citation-sized chunks, without ellipses."""
    out = []
    start = 0
    while start < len(span.text):
        end = min(start + limit, len(span.text))
        if end < len(span.text):
            boundary = span.text.rfind(" ", start + 1, end)
            if boundary > start:
                end = boundary + 1
        out.append(citation(span, start, end))
        start = end
    return out


def sentences(text: str) -> Iterator[tuple[int, int]]:
    """Conservative sentence boundaries: no decimal split and no rewriting."""
    start = 0
    for match in _SENTENCE_END.finditer(text):
        if _ABBREVIATION.search(text[start : match.end()]):
            continue
        while start < match.end() and text[start].isspace():
            start += 1
        yield start, match.end()
        start = match.end()
    while start < len(text) and text[start].isspace():
        start += 1
    if start < len(text):
        yield start, len(text)
