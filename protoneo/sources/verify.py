"""Mechanical citation verification (architecture §8.7, decision D-06).

A quote is verified when its normalized text occurs in the cited span on word
boundaries, or when at least 85% of the quote's tokens align IN ORDER with a
bounded window of span tokens (a longest common subsequence). On the aligned
stretch of the span, critical tokens must agree exactly: every number with its
minus sign, every negation (not, no, never, without, cannot, nor, neither, none,
and n't forms) and every word that sets a claim's direction or scope (faster,
higher, increases, outperforms, before, most, always...) in the quote must occur
there, and a negation there that the quote lacks fails the quote. A quote that
drops a "not", changes a number, turns "faster" into "slower" or reorders
clauses therefore does not verify. Alignment also runs over the span joined with its
neighbor, for quotes that cross a span boundary; running text's neighbor is
the next running text, past a figure, table or caption set between. Quotes shorter than four
tokens, such as numbers and table cells, need an exact normalized match.

Normalization absorbs what parsed documents and model quotes disagree on:
ligatures and non-breaking spaces (NFKC), soft hyphens, Markdown emphasis
markers, curly quotes, dash variants, hyphenated line breaks and case. An
ellipsis in a quote marks a gap: every fragment must verify against the same
text, each after the one before it. A quote that fails is tried again with PDF
extraction's layout undone on both sides: a spaced number separator or minus
sign closes up ("10 . 75" reads 10.75), and a subscript underscore reads as a
space ("T_comp" reads "T comp"). The quote alone may also close up a range of
two decimals, as a parse that lost its dash prints it ("2.4-4.7" reads 2.44.7);
a span that kept its dash holds the quote to the same two numbers.

A citation whose quote does not verify at its span is looked for in the rest of
that span's source: a quote of six tokens or more that verifies elsewhere moves
there, to the nearest span that holds it, since the words are the document's
even when the model named the wrong place for them.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from decimal import Decimal, InvalidOperation
from typing import Literal

from protoneo.core.spec import Citation, Span
from protoneo.sources.render import group_by_source, resolve_span_ref

__all__ = [
    "MAX_ALIGNED_WINDOWS",
    "MIN_RELOCATE_TOKENS",
    "MIN_WINDOW_TOKENS",
    "NEGATIONS",
    "SUBSTANTIVE_KINDS",
    "WINDOW_OVERLAP",
    "QuoteStatus",
    "SpanLookup",
    "UNSUPPORTED_NUMBERS_KEY",
    "Verification",
    "event_verification",
    "normalize",
    "tokens",
    "unsupported_numbers",
    "verify_citations",
    "verify_quote",
]

QuoteStatus = Literal["verified", "unverified"]
# Identical to the ledger's Verification (§6.1). The sources layer cannot import ledger.
Verification = Literal["verified", "partially_verified", "unverified", "uncited", "not_applicable"]

MIN_WINDOW_TOKENS = 4
MIN_RELOCATE_TOKENS = 6
WINDOW_OVERLAP = 0.85
MAX_ALIGNED_WINDOWS = 32
NEGATIONS: frozenset[str] = frozenset(
    {"not", "no", "never", "without", "cannot", "nor", "neither", "none"}
)
# Words that set which way a claim goes, or how much of a set it covers. A quote that
# swaps one for another ("faster" for "slower") is not a small difference.
_DIRECTIONS: frozenset[str] = frozenset(
    """
    more less fewer greater smaller larger higher lower bigger longer shorter faster slower
    better worse most least fewest greatest smallest largest highest lowest biggest longest
    shortest fastest slowest best worst increase increases increased increasing decrease
    decreases decreased decreasing rise rises rose risen rising fall falls fell fallen falling
    grow grows grew grown growing shrink shrinks shrank shrunk shrinking drop drops dropped
    dropping improve improves improved improving degrade degrades degraded degrading worsen
    worsens worsened worsening outperform outperforms outperformed outperforming underperform
    underperforms underperformed underperforming exceed exceeds exceeded exceeding gain gains
    loss losses speedup speedups slowdown slowdowns above below before after all many few
    some always often usually sometimes rarely seldom
    """.split()
)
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
# A minus sign: a dash on a digit's front, after a space, an opening bracket or a
# relation, but not after a number, where the dash is a range the parse spaced ("62 -64%").
_SIGN = r"(?<![^\s(\[{=:;,/<>~≈])(?<![\d%×)\]]\s)-(?=\d)"
_SIGNED_TOKEN_RE = re.compile(rf"(?:{_SIGN})?[^\W_]+(?:[.,][^\W_]+)*")
_ELLIPSIS_RE = re.compile(r"\s*[\[(]?\s*\.{3,}\s*[\])]?\s*")
_EDGE = " \"'"
# Quoting habits add these at the two outer ends of a quote ("in shuffled
# order," or ("...")). Only those ends are trimmed; interior characters count.
_OUTER = " ,.;:!?\"'()"
_CONTRACTIONS = (
    (re.compile(r"\bcan't\b|\bcannot\b"), "can not"),
    (re.compile(r"\bwon't\b"), "will not"),
)
_NT_RE = re.compile(r"n't\b")
# PDF text extraction can space the separator inside a number ("67 , 878", "95 . 6%")
# and set a subscript off with a space ("T comp"), where a quote writes T_comp. Prose
# never puts a space before a separator, so only that pattern closes up.
_SPACED_SEPARATOR_RE = re.compile(r"(?<=\d)\s+([.,])\s*(?=\d)")
_SPACED_UNIT_RE = re.compile(r"(?<=\d)\s+(?=[%×])")
# U+2212 is only ever a minus, so a space after it is the PDF's, as in "− 0.3".
_SPACED_MINUS_RE = re.compile(r"\u2212\s+(?=\d)")
_SUBSCRIPT_RE = re.compile(r"(?<=[^\W_])_(?=[^\W_])")
_DECIMAL_RANGE_RE = re.compile(r"(?<=\d\.\d)(\d*)\s*[-\u2010-\u2015\u2212]\s*(?=\d+\.\d)")
# What a page sets into the running text, which reads on past it.
_FLOATS = frozenset({"figure", "table", "caption"})
_FLOATS_PASSED = 4


def normalize(text: str) -> str:
    """The comparison form of ``text``. Quotes and spans go through the same steps."""
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE)
    text = _EMPHASIS_RE.sub("", text.translate(_QUOTES))
    text = _JOIN_RE.sub("", text).casefold()
    return _SPACE_RE.sub(" ", text).strip()


def tokens(normalized: str) -> list[str]:
    """Word and number tokens of normalized text. Decimals such as 41.2 stay whole."""
    return _TOKEN_RE.findall(normalized)


def _exact_end(fragment: str, text: str, after: int) -> int | None:
    """Where the first exact match of ``fragment`` at token ``after`` or later ends, as a
    token index, or None. The match cannot start or end inside a word or number.

    As in ``tokens``, 41.2 and 41,000 are single numbers, so "41" does not match
    inside either, and a minus sign is the number's own, so "12.5" does not match
    "-12.5".
    """
    pattern = re.escape(fragment)
    if fragment[:1].isalnum():
        pattern = rf"(?<![^\W_])(?<![^\W_][.,])(?<!{_SIGN})" + pattern
    if fragment[-1:].isalnum():
        pattern = pattern + r"(?![^\W_]|[.,][^\W_])"
    found, pos = re.compile(pattern), 0
    while (m := found.search(text, pos)) is not None:
        if len(_alignment_tokens(text[: m.start()])) >= after:
            return len(_alignment_tokens(text[: m.end()]))
        pos = m.start() + 1
    return None


def _alignment_tokens(normalized: str) -> list[str]:
    """Tokens for ordered alignment: contracted negations spelled out as ``not``, and a
    number's minus sign kept on it."""
    for pattern, spelled in _CONTRACTIONS:
        normalized = pattern.sub(spelled, normalized)
    return _SIGNED_TOKEN_RE.findall(_NT_RE.sub(" not", normalized))


def _is_critical(token: str) -> bool:
    return token in NEGATIONS or token in _DIRECTIONS or any(ch.isdigit() for ch in token)


def _lcs_pairs(quote: list[str], window: list[str]) -> list[tuple[int, int]]:
    """(quote index, window index) pairs of a longest in-order alignment."""
    n, w = len(quote), len(window)
    table = [[0] * (w + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row, below = table[i], table[i + 1]
        for j in range(w - 1, -1, -1):
            row[j] = below[j + 1] + 1 if quote[i] == window[j] else max(below[j], row[j + 1])
    pairs: list[tuple[int, int]] = []
    i = j = 0
    while i < n and j < w:
        if quote[i] == window[j]:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def _candidate_starts(quote: list[str], text: list[str], size: int, need_hits: int) -> list[int]:
    """Window starts whose multiset overlap could still reach ``need_hits`` in order.

    The multiset overlap of a window bounds its in-order alignment from above, so
    a single O(len(text)) pass prunes the windows the alignment must examine.
    """
    need = Counter(quote)
    window = Counter(text[:size])
    hits = sum((need & window).values())
    scored = [(hits, 0)]
    for i in range(size, len(text)):
        out, into = text[i - size], text[i]
        if out != into:
            if window[out] <= need[out]:
                hits -= 1
            window[out] -= 1
            window[into] += 1
            if window[into] <= need[into]:
                hits += 1
        scored.append((hits, i - size + 1))
    good = sorted((s for s in scored if s[0] >= need_hits), key=lambda s: (-s[0], s[1]))
    return [start for _, start in good[:MAX_ALIGNED_WINDOWS]]


def _critical_tokens_agree(quote: list[str], region: list[str]) -> bool:
    """Numbers and negations in the quote occur in the region, and no extra negation does."""
    have = Counter(t for t in region if _is_critical(t))
    want = Counter(t for t in quote if _is_critical(t))
    if want - have:
        return False
    return not any(have[t] > want[t] for t in have if t in NEGATIONS)


def _ordered_match(quote: list[str], text: list[str]) -> int | None:
    """Where enough quote tokens align in order with one bounded window of ``text``: the
    index just past the last aligned token of the earliest such window, or None."""
    need_hits = math.ceil(WINDOW_OVERLAP * len(quote))
    size = min(len(text), 2 * len(quote) - need_hits + 2)
    for start in sorted(_candidate_starts(quote, text, size, need_hits)):
        window = text[start : start + size]
        pairs = _lcs_pairs(quote, window)
        if len(pairs) < need_hits:
            continue
        # Unmatched quote tokens at either edge widen the region by as many span
        # tokens, so a negation just outside the matched stretch is still seen.
        first = max(0, start + pairs[0][1] - pairs[0][0])
        last = start + pairs[-1][1] + len(quote) - pairs[-1][0]
        if _critical_tokens_agree(quote, text[first:last]):
            return start + pairs[-1][1] + 1
    return None


def _fragment_end(fragment: str, text: str, text_tokens: list[str], after: int) -> int | None:
    """Where ``fragment`` matches ``text`` at token ``after`` or later: the token index
    just past the match, or None."""
    quote_tokens = tokens(fragment)
    if not quote_tokens:
        return None
    end = _exact_end(fragment, text, after)
    if end is not None or len(quote_tokens) < MIN_WINDOW_TOKENS:
        return end
    found = _ordered_match(_alignment_tokens(fragment), text_tokens[after:])
    return None if found is None else after + found


def _fragments(quote: str) -> list[str]:
    trimmed = normalize(quote).strip(_OUTER)
    parts = (part.strip(_EDGE) for part in _ELLIPSIS_RE.split(trimmed))
    return [part for part in parts if part]


def _layout_form(text: str, *, ranges: bool = False) -> str:
    """``text`` with spaced number separators and minus signs closed up and subscript
    underscores as spaces. With ``ranges``, a decimal range's dash goes too ("2.4-4.7" ->
    "2.44.7")."""
    text = _SPACED_SEPARATOR_RE.sub(r"\1", _SPACED_MINUS_RE.sub("\u2212", text))
    if ranges:
        text = _DECIMAL_RANGE_RE.sub(r"\1", text)
    return _SUBSCRIPT_RE.sub(" ", _SPACED_UNIT_RE.sub("", text))


def _matches(quote: str, candidates: list[str]) -> bool:
    """Whether every fragment of ``quote`` matches one candidate, each after the last."""
    fragments = _fragments(quote)
    for candidate in candidates if fragments else []:
        text = normalize(candidate)
        text_tokens = _alignment_tokens(text)
        at: int | None = 0
        for fragment in fragments:
            if at is None or (at := _fragment_end(fragment, text, text_tokens, at)) is None:
                break
        if at is not None:
            return True
    return False


def verify_quote(
    quote: str, span: Span, neighbors: tuple[Span | None, Span | None] = (None, None)
) -> QuoteStatus:
    """Whether ``quote`` occurs in ``span``, alone or joined with a neighbor (§8.7).

    Candidates are the span, span + next and previous + span. Every
    ellipsis-separated fragment of the quote must match within one candidate. A
    quote that fails as written is tried again with both sides in layout form,
    so "10.75" and "T_comp" match extracted text that reads "10 . 75" and
    "T comp". Only the quote may also lose a decimal range's dash, to match a
    parse that dropped it ("2.44.7"); a source that kept its dash holds the
    quote to the same two numbers, so "2.44-4.7" never matches "2.4-44.7".
    """
    prev, nxt = neighbors
    candidates = [span.text]
    if nxt is not None:
        candidates.append(span.text + "\n" + nxt.text)
    if prev is not None:
        candidates.append(prev.text + "\n" + span.text)
    if _matches(quote, candidates):
        return "verified"
    laid = [_layout_form(c) for c in candidates]
    for laid_quote in dict.fromkeys((_layout_form(quote), _layout_form(quote, ranges=True))):
        if (laid_quote, laid) != (quote, candidates) and _matches(laid_quote, laid):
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
        self._word_sets: dict[str, frozenset[str]] = {}

    def resolve(self, ref: str) -> Span | None:
        span_id = resolve_span_ref(ref, self._by_seq, self._by_id)
        return self._by_id[span_id] if span_id is not None else None

    def relocate(self, quote: str, cited: Span) -> Span | None:
        """The span of ``cited``'s source that holds ``quote``, when ``cited`` does not.

        A model can copy a passage word for word and name a span a page away from
        it. The words are still the document's, so the citation can move to where
        they are: a span that holds the quote alone or, failing any, one that holds
        it joined with a neighbor; of several, the one nearest ``cited``. A quote of
        fewer than ``MIN_RELOCATE_TOKENS`` tokens is too common to place this way.
        """
        said = tokens(normalize(quote))
        if len(said) < MIN_RELOCATE_TOKENS:
            return None
        want = set(said)
        k, at = self._position[cited.span_id]
        # A span must hold half the quote's words to be read; one side of a quote
        # that crosses into a neighbor always does.
        near = [
            s
            for s in self._groups[k]
            if s.span_id != cited.span_id and 2 * len(want & self._words(s)) >= len(want)
        ]
        for joined in (False, True):
            hits = [
                s
                for s in near
                if verify_quote(quote, s, self.neighbors(s) if joined else (None, None))
                == "verified"
            ]
            if hits:
                return min(hits, key=lambda s: abs(self._position[s.span_id][1] - at))
        return None

    def _words(self, span: Span) -> frozenset[str]:
        if (words := self._word_sets.get(span.span_id)) is None:
            words = self._word_sets[span.span_id] = frozenset(tokens(normalize(span.text)))
        return words

    def neighbors(self, span: Span) -> tuple[Span | None, Span | None]:
        """The spans either side; for running text, the running text past any floats."""
        k, i = self._position[span.span_id]
        group = self._groups[k]

        def beside(step: int) -> Span | None:
            j = i + step
            while (
                span.kind not in _FLOATS
                and 0 <= j < len(group)
                and group[j].kind in _FLOATS
                and abs(j - i) <= _FLOATS_PASSED
            ):
                j += step
            return group[j] if 0 <= j < len(group) else None

        return beside(-1), beside(1)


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
    if status == "unverified" and (holder := lookup.relocate(citation.quote, span)) is not None:
        span, status = holder, "verified"
    return citation.model_copy(update={"span_id": span.span_id, "status": status})


def verify_citations(
    citations: Iterable[Citation],
    span_lookup: SpanLookup,
    event_exists: Callable[[str], bool] | None = None,
) -> list[Citation]:
    """Citations with ``status`` set and span references rewritten to full span IDs.

    A span reference that does not resolve is ``missing_span``. A span citation
    with an empty quote is ``unverified``. A quote found in another span of the
    cited source instead verifies there, and the citation names that span (see
    ``SpanLookup.relocate``). Event citations verify by existence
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


UNSUPPORTED_NUMBERS_KEY = "unsupported_numbers"

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_NUMBER_RE = re.compile(_NUMBER)
_CLAIM_NUMBER_RE = re.compile(rf"(?<![\w.,^])(?<!\^[-\u2212])(?:{_NUMBER})")
_UNIT_RE = re.compile(
    r"\s?(?:%|×|x(?![^\W\d_])|(?:[kmgtp]i?b|[kmg]bps|[kmg]hz|[mµun]?s|min|ms)(?![^\W\d_]))",
    re.IGNORECASE,
)
# A reference keyword, then any list of earlier reference numbers ("Sections 4.2
# and 4.3", "Eqs. (2)-(5)"), right before the number.
_REFERENCE_BEFORE_RE = re.compile(
    r"(?:\b(?:sections?|sec\.|secs\.|tables?|tab\.|figures?|figs?\.|eqs?\.|equations?"
    r"|algorithms?|alg\.|listings?|appendix|appendices|refs?\.|lines?|pages?|pp?\.)|§|\[)"
    r"\s*\(?(?:[\d.]+[a-z]?\)?\s*(?:,|;|and|or|to|-|\u2013)\s*\(?)*$",
    re.IGNORECASE,
)
_REFERENCE_AFTER_RE = re.compile(r"\s*\]")
# NFKC would read "16³" as 163, so a superscript is set off as an exponent first.
_SUPERSCRIPT_RE = re.compile("[\u2070\u00b9\u00b2\u00b3\u2074-\u207b]+")
# A thousands group set off by a space where the page printed a thin one ("53 253 ns").
# Only a lone pair joins, so a list that lost its commas ("1 5 10 25 50") does not.
_SPACED_THOUSANDS_RE = re.compile(
    r"(?<![\d.,])(?<![\d.,]\s)(?<![\d.,]\s\s)(\d{1,3})[ \u00a0\u2009\u202f]{1,2}"
    r"(\d{3}(?:\.\d+)?)(?![\d.,]?\d)(?!\s{1,2}\d)"
)
# A decimal range whose dash the extraction dropped ("8.710.6" for 8.7-10.6); it
# can only be read apart against a range the text states, never on its own.
_MERGED_RANGE_RE = re.compile(r"(?<![\d.])\d+\.\d+\.\d+(?![\d.])")
_TEXT_RANGE_RE = re.compile(r"(?<![\d.])(\d+\.\d+)\s*[-\u2010-\u2015\u2212]\s*(\d+\.\d+)(?![\d.])")


def _number_text(text: str) -> str:
    text = _SUPERSCRIPT_RE.sub(lambda m: "^" + unicodedata.normalize("NFKC", m.group()), text)
    return unicodedata.normalize("NFKC", text)


def _canonical_number(raw: str) -> str | None:
    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None
    return format(value.normalize(), "f")


def _quantities(text: str) -> list[tuple[str, str]]:
    """(surface, canonical value) of each quantitative number in ``text``.

    Quantitative means a decimal, a number with a unit or percent sign, or an
    integer of three or more digits that is not a year. Numbers that name a
    section, table, figure, equation, listing or reference are skipped.
    """
    found: list[tuple[str, str]] = []
    for m in _CLAIM_NUMBER_RE.finditer(text):
        raw, end = m.group(), m.end()
        unit = _UNIT_RE.match(text, end)
        if unit is None and end < len(text) and text[end].isalpha():
            continue
        if _REFERENCE_BEFORE_RE.search(
            text, max(0, m.start() - 80), m.start()
        ) or _REFERENCE_AFTER_RE.match(text, end):
            continue
        digits = raw.replace(",", "")
        if unit is None and "." not in raw:
            if len(digits) < 3 or (len(digits) == 4 and 1900 <= int(digits) <= 2099):
                continue
        value = _canonical_number(raw)
        if value is not None:
            found.append((text[m.start() : unit.end() if unit else end].strip(), value))
    return found


def _evidence_values(texts: Iterable[str]) -> set[str]:
    """The values in ``texts``, read as written and with spaced separators closed up."""
    values: set[str] = set()
    for text in texts:
        text = _number_text(text)
        closed = _SPACED_SEPARATOR_RE.sub(r"\1", text)
        for form in (text, closed, _SPACED_THOUSANDS_RE.sub(r"\1\2", closed)):
            for raw in _NUMBER_RE.findall(form):
                value = _canonical_number(raw)
                if value is not None:
                    values.add(value)
    return values


def unsupported_numbers(text: str, evidence: Iterable[str]) -> list[str]:
    """Quantitative numbers in ``text`` that occur in none of the ``evidence`` texts.

    Values compare after dropping thousands separators and trailing zeros, so
    "1,024" equals "1024" and "3.0" equals "3". A percentage is also supported
    by its fraction, so "37%" is supported by "0.37". Evidence extracted as
    "67 , 878", "95 . 6" or "53 253" supports 67,878, 95.6 and 53,253, and
    "8.710.6", a range whose dash was lost, supports the range 8.7-10.6 the
    text states. A superscript is an exponent, so "16³" is not 163. Units are
    not compared, which keeps the check conservative.
    """
    evidence = list(evidence)
    have = _evidence_values(evidence)
    text = _number_text(text)
    merged = {m for e in evidence for m in _MERGED_RANGE_RE.findall(_number_text(e))}
    for low, high in _TEXT_RANGE_RE.findall(text):
        if low + high in merged:
            have.update(v for v in (_canonical_number(low), _canonical_number(high)) if v)
    missing: list[str] = []
    for surface, value in _quantities(text):
        if value in have:
            continue
        if surface.endswith("%") and format((Decimal(value) / 100).normalize(), "f") in have:
            continue
        if surface not in missing:
            missing.append(surface)
    return missing
