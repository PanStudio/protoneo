"""Mechanical citation verification (architecture §8.7, decision D-06).

A quote is verified when its normalized text occurs in the cited span, or when
a window of span tokens the length of the quote shares at least 85% of the
quote's tokens as a multiset. Windows also run over the span joined with its
neighbor, for quotes that cross a span boundary. Quotes shorter than four
tokens, such as numbers and table cells, need an exact normalized match.

Normalization absorbs what parsed documents and model quotes disagree on:
ligatures and non-breaking spaces (NFKC), soft hyphens, Markdown emphasis
markers, curly quotes, dash variants, hyphenated line breaks and case. An
ellipsis in a quote marks a gap: every fragment must verify against the same
text.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from typing import Literal

from protoneo.core.spec import Citation, Span
from protoneo.sources.render import group_by_source, resolve_span_ref

__all__ = [
    "MIN_WINDOW_TOKENS",
    "SUBSTANTIVE_KINDS",
    "WINDOW_OVERLAP",
    "QuoteStatus",
    "SpanLookup",
    "Verification",
    "event_verification",
    "normalize",
    "tokens",
    "verify_citations",
    "verify_quote",
]

QuoteStatus = Literal["verified", "unverified"]
# Identical to the ledger's Verification (§6.1). The sources layer cannot import ledger.
Verification = Literal["verified", "partially_verified", "unverified", "uncited", "not_applicable"]

MIN_WINDOW_TOKENS = 4
WINDOW_OVERLAP = 0.85
SUBSTANTIVE_KINDS: frozenset[str] = frozenset(
    {"claim", "evidence", "challenge", "correction", "answer"}
)

_INVISIBLE = dict.fromkeys(map(ord, "­​‌‍⁠﻿"))
_QUOTES = str.maketrans(
    {c: "'" for c in "‘’‚‛′´"} | {c: '"' for c in "“”„‟″«»"} | {c: "-" for c in "‐‑‒–—―−﹘﹣－"}
)
_EMPHASIS_RE = re.compile(r"\*+|_+|`+|\\(?=[^\w\s])")
# A hyphen touching a letter on one side and a letter or digit on the other is
# dropped with any whitespace after it. This joins "check-\npoint" and Docling's
# "check- point", and makes "check-point" equal "checkpoint", on both sides alike.
_JOIN_RE = re.compile(r"(?<=[^\W\d_])-\s*(?=[^\W_])|(?<=[^\W_])-\s*(?=[^\W\d_])")
_SPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[^\W_]+(?:[.,][^\W_]+)*")
_ELLIPSIS_RE = re.compile(r"\s*[\[(]?\s*\.{3,}\s*[\])]?\s*")
_EDGE = " \"'"


def normalize(text: str) -> str:
    """The comparison form of ``text``. Quotes and spans go through the same steps."""
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE)
    text = _EMPHASIS_RE.sub("", text.translate(_QUOTES))
    text = _JOIN_RE.sub("", text).casefold()
    return _SPACE_RE.sub(" ", text).strip()


def tokens(normalized: str) -> list[str]:
    """Word and number tokens of normalized text. Decimals such as 41.2 stay whole."""
    return _TOKEN_RE.findall(normalized)


def _exact(fragment: str, text: str) -> bool:
    """Substring match that cannot start or end inside a word or number."""
    pattern = re.escape(fragment)
    if fragment[:1].isalnum():
        pattern = r"(?<![^\W_])" + pattern
    if fragment[-1:].isalnum():
        pattern = pattern + r"(?![^\W_])"
    return re.search(pattern, text) is not None


def _best_window_overlap(quote: list[str], text: list[str]) -> float:
    """The best multiset overlap between ``quote`` and any same-length window of ``text``."""
    need = Counter(quote)
    size = min(len(quote), len(text))
    window = Counter(text[:size])
    hits = sum((need & window).values())
    best = hits
    for i in range(size, len(text)):
        out, into = text[i - size], text[i]
        if out == into:
            continue
        if window[out] <= need[out]:
            hits -= 1
        window[out] -= 1
        window[into] += 1
        if window[into] <= need[into]:
            hits += 1
        best = max(best, hits)
    return best / len(quote)


def _fragment_matches(fragment: str, text: str, text_tokens: list[str]) -> bool:
    quote_tokens = tokens(fragment)
    if len(quote_tokens) < MIN_WINDOW_TOKENS:
        return bool(quote_tokens) and _exact(fragment, text)
    if fragment in text:
        return True
    return _best_window_overlap(quote_tokens, text_tokens) >= WINDOW_OVERLAP


def _fragments(quote: str) -> list[str]:
    parts = (part.strip(_EDGE) for part in _ELLIPSIS_RE.split(normalize(quote)))
    return [part for part in parts if part]


def verify_quote(
    quote: str, span: Span, neighbors: tuple[Span | None, Span | None] = (None, None)
) -> QuoteStatus:
    """Whether ``quote`` occurs in ``span``, alone or joined with a neighbor (§8.7).

    Candidates are the span, span + next and previous + span. Every
    ellipsis-separated fragment of the quote must match within one candidate.
    """
    fragments = _fragments(quote)
    if not fragments:
        return "unverified"
    prev, nxt = neighbors
    candidates = [span.text]
    if nxt is not None:
        candidates.append(span.text + "\n" + nxt.text)
    if prev is not None:
        candidates.append(prev.text + "\n" + span.text)
    for candidate in candidates:
        text = normalize(candidate)
        text_tokens = tokens(text)
        if all(_fragment_matches(f, text, text_tokens) for f in fragments):
            return "verified"
    return "unverified"


class SpanLookup:
    """Resolves citation span references and finds each span's neighbors.

    Built from the same span list that was rendered, so source indexes in
    markers such as ``s2:12`` agree with ``render_full``.
    """

    def __init__(self, spans: Iterable[Span]) -> None:
        self._groups = group_by_source(spans)
        self._by_seq = [{s.seq: s for s in group} for group in self._groups]
        self._by_id = {s.span_id: s for group in self._groups for s in group}
        self._position = {
            s.span_id: (k, i) for k, group in enumerate(self._groups) for i, s in enumerate(group)
        }

    def resolve(self, ref: str) -> Span | None:
        span_id = resolve_span_ref(ref, self._by_seq, self._by_id)
        return self._by_id[span_id] if span_id is not None else None

    def neighbors(self, span: Span) -> tuple[Span | None, Span | None]:
        k, i = self._position[span.span_id]
        group = self._groups[k]
        prev = group[i - 1] if i > 0 else None
        nxt = group[i + 1] if i + 1 < len(group) else None
        return prev, nxt


def _check(
    citation: Citation,
    lookup: SpanLookup,
    event_exists: Callable[[str], bool] | None,
) -> Citation:
    if citation.span_id is None:
        if citation.event_id is None:
            return citation.model_copy(update={"status": "missing_span"})
        if event_exists is None:
            return citation.model_copy(update={"status": "not_checked"})
        found = event_exists(citation.event_id)
        return citation.model_copy(update={"status": "verified" if found else "unverified"})
    span = lookup.resolve(citation.span_id)
    if span is None:
        return citation.model_copy(update={"status": "missing_span"})
    status = verify_quote(citation.quote, span, lookup.neighbors(span))
    return citation.model_copy(update={"span_id": span.span_id, "status": status})


def verify_citations(
    citations: Iterable[Citation],
    span_lookup: SpanLookup,
    event_exists: Callable[[str], bool] | None = None,
) -> list[Citation]:
    """Citations with ``status`` set and span references rewritten to full span IDs.

    A span reference that does not resolve is ``missing_span``. A span citation
    with an empty quote is ``unverified``. Event citations verify by existence
    through ``event_exists`` (which also decides visibility) and stay
    ``not_checked`` without it.
    """
    return [_check(c, span_lookup, event_exists) for c in citations]


def event_verification(kind: str, citations: Sequence[Citation]) -> Verification:
    """The event-level verification for an event of ``kind`` with checked citations (§8.7)."""
    if not citations:
        return "uncited" if kind in SUBSTANTIVE_KINDS else "not_applicable"
    verified = sum(1 for c in citations if c.status == "verified")
    if verified == len(citations):
        return "verified"
    return "partially_verified" if verified else "unverified"
