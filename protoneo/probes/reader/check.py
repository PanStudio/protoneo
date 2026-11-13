"""The reader's answer contract and its mechanical verification.

The model answers ``{"paragraphs": [{"text", "cites"}], "coverage", "unstated"}``.
``parse_answer`` validates that shape. ``check_answer`` resolves every
citation, verifies each quote against its span (or record event), and checks
each paragraph on its own evidence: every number in its text, small integers
and years included, must occur in one of its verified quotes, and words it puts
in quotation marks must occur in a span it cites. ``unstated`` is uncited, so
it may only be empty or one of the two stock refusals. These mirror the checks
of protoneo/eval/reading.py, so an answer the service calls grounded passes them.
Before any check, a stock refusal that contradicts the answer's source coverage
is reworded to the other one (``normalize_refusal``): with the whole source,
"The source does not say."; with selected spans, whose silence is not the
source's, "The supplied passages do not establish this."
Nothing here trusts the model's own claims about verification.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from jsonschema import Draft202012Validator

from protoneo.core.reading import ReaderParagraph
from protoneo.core.spec import Citation, CitationStatus, Span
from protoneo.probes.report_writer import strip_markers
from protoneo.sources.verify import SpanLookup, unsupported_numbers, verify_quote

__all__ = [
    "ANSWER_SCHEMA", "FORMAT_RULES", "FULL_REFUSAL", "MAX_QUOTE", "PACK_REFUSAL",
    "REFUSAL_NORMALIZED", "Checked", "check_answer", "direct_quotes", "normalize_refusal",
    "number_gaps", "parse_answer", "unstated_is_refusal",
]  # fmt: skip

MAX_QUOTE = 600
FULL_REFUSAL = "The source does not say."
"""``unstated`` when the whole source was supplied and part of the question is missing."""
PACK_REFUSAL = "The supplied passages do not establish this."
"""The same when only some spans were supplied: their silence is not the source's."""
REFUSAL_NORMALIZED = "refusal_normalized"
"""The answer flag for a stock refusal reworded to match the source coverage."""
_SENTENCE_END = r"(?=[.!]|\s*\Z)"
"""Only the whole stock sentence: "The source does not say whether ..." stays as written."""
_MISMATCHED = {
    FULL_REFUSAL: (
        re.compile(r"\b(t)he\s+supplied\s+passages\s+do\s+not\s+establish\s+this" + _SENTENCE_END,
                   re.I),
        "he source does not say",
    ),
    PACK_REFUSAL: (
        re.compile(r"\b(t)he\s+source\s+does\s+not\s+say" + _SENTENCE_END, re.I),
        "he supplied passages do not establish this",
    ),
}  # fmt: skip
"""For each coverage's refusal, the other refusal's words and their replacement."""
_NULLABLE = {"type": ["string", "null"]}
ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "paragraphs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "cites": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "span_id": _NULLABLE,
                                "event_id": _NULLABLE,
                                "quote": {"type": "string"},
                            },  # fmt: skip
                            "required": ["span_id", "event_id", "quote"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["text", "cites"],
                "additionalProperties": False,
            },
        },
        "coverage": {"type": "string", "enum": ["answered", "partial", "not_stated"]},
        "unstated": {"type": "string"},
    },
    "required": ["paragraphs", "coverage", "unstated"],
    "additionalProperties": False,
}

FORMAT_RULES = """\
Answer with one JSON object {"paragraphs": [...], "coverage": "...", "unstated": "..."}.
- paragraphs: the answer, one object {"text", "cites"} per paragraph. text is plain prose \
without span or event markers. cites is the evidence for that paragraph, each \
{"span_id", "event_id", "quote"}: for a source passage set span_id to its marker without \
brackets (for example "s:12"), event_id to null, and quote the span word for word; for a \
record event set event_id to its id (for example "e7"), span_id to null, and quote its text. \
Every paragraph cites at least one passage. Every number in a paragraph's text, \
including years, counts and section, figure or table numbers, must appear in one of that \
paragraph's own quotes. Words in quotation marks must be copied exactly from a cited span.
- coverage: "answered" when the evidence answers the whole question, "partial" when it \
answers part of it, "not_stated" when it answers none of it (paragraphs may then be empty).
- unstated: empty when the evidence answers everything the question asks. Otherwise \
exactly "The source does not say." when the whole source was supplied, or exactly "The \
supplied passages do not establish this." when only some spans were, and nothing else: \
no numbers, quotations or explanations. Anything the evidence does say belongs in a cited \
paragraph."""

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")
_VALIDATOR = Draft202012Validator(ANSWER_SCHEMA)
_RECORD = "record"
# The same number, list-prefix, quotation and stock-refusal rules as protoneo/eval/reading.py.
_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_LIST_PREFIX = re.compile(r"^\s*\d+[.)]\s+", re.M)
_REFUSALS = frozenset(r.casefold().removesuffix(".") for r in (FULL_REFUSAL, PACK_REFUSAL))
_DIRECT_QUOTE = re.compile(
    r""""([^"\n]+)"|\u201c([^\u201d\n]+)\u201d|\u2018([^\u2019\n]+)\u2019"""
    r"""|(?<!\w)'([^'\n]+)'(?!\w)|(?<!`)`([^`\n]+)`(?!`)"""
)


def _values(text: str) -> set[Decimal]:
    return {Decimal(m.group().replace(",", "")) for m in _NUMBER.finditer(text)}


def number_gaps(text: str, evidence: Sequence[str]) -> list[str]:
    """Numbers in ``text`` that no ``evidence`` quote contains.

    The quantitative check of ``unsupported_numbers`` plus every integer, year,
    count and section number by value, ignoring list prefixes such as "2. ".
    """
    gaps = unsupported_numbers(text, evidence)
    have, reported = _values("\n".join(evidence)), _values(" ".join(gaps))
    for match in _NUMBER.finditer(_LIST_PREFIX.sub("", text)):
        value = Decimal(match.group().replace(",", ""))
        if value not in have and value not in reported:
            gaps.append(match.group())
            reported.add(value)
    return gaps


def direct_quotes(text: str) -> list[str]:
    """Words ``text`` puts in straight, curly or back quotes."""
    return [
        next(g for g in m.groups() if g is not None).strip() for m in _DIRECT_QUOTE.finditer(text)
    ]


def parse_answer(content: str) -> tuple[dict[str, Any] | None, list[str]]:
    """The answer object, or ``None`` and the reasons it breaks the contract."""
    try:
        data = json.loads(_FENCE.sub("", content))
    except json.JSONDecodeError as exc:
        return None, [f"the answer is not valid JSON ({exc.msg} at character {exc.pos})"]
    errors = sorted(_VALIDATOR.iter_errors(data), key=lambda e: list(e.absolute_path))
    if errors:
        return None, [
            f"{'/'.join(str(p) for p in e.absolute_path) or 'answer'}: {e.message}"
            for e in errors[:8]
        ]
    return data, []


@dataclass(frozen=True)
class Checked:
    paragraphs: list[ReaderParagraph]
    coverage: str
    unstated: str
    problems: list[str]
    flags: list[str]

    @property
    def grounded(self) -> bool:
        return not self.problems and all(p.grounded for p in self.paragraphs)


def check_answer(
    data: Mapping[str, Any],
    lookup: SpanLookup,
    record: Mapping[str, str] | None,
    question: str = "",
    refusal: str = FULL_REFUSAL,
) -> Checked:
    """Verified paragraphs and the problems a repair attempt should fix.

    ``record`` maps the bound run's event ids to their text; ``None`` means the
    conversation has no run, so event citations cannot verify. ``refusal`` is
    the stock refusal the prompt's source coverage calls for; repairs name it,
    but either stock refusal passes, as in the evaluation. The other stock
    refusal is first reworded to ``refusal``, in ``unstated`` and in every
    paragraph, and the result is flagged ``REFUSAL_NORMALIZED``.
    """
    data, flags = _normalized(data, refusal)
    problems: list[str] = []
    paragraphs = [
        _paragraph(n, raw, lookup, record, question, problems)
        for n, raw in enumerate(data["paragraphs"], start=1)
    ]
    coverage, unstated = str(data["coverage"]), str(data["unstated"])
    if coverage != "not_stated" and not paragraphs:
        problems.append(f'coverage is "{coverage}" but there are no paragraphs')
    if not unstated.strip() and not paragraphs:
        problems.append(
            "the answer is empty; when the evidence does not answer, set unstated to "
            f'"{refusal}"'
        )
    elif not unstated_is_refusal(unstated):
        problems.append(
            f'unstated is {" ".join(unstated.split())[:80]!r}, but it holds only "{refusal}" or '
            "nothing, with no other words; put anything the evidence does say in a cited paragraph"
        )
    return Checked(paragraphs, coverage, unstated.strip(), problems, flags)


def normalize_refusal(text: str, refusal: str) -> str:
    """``text`` with the other stock refusal sentence reworded as ``refusal``.

    With the whole source (``FULL_REFUSAL``), "The supplied passages do not
    establish this" understates what the reader saw; with selected spans
    (``PACK_REFUSAL``), "The source does not say" overclaims. Only a whole
    sentence is reworded, ending the text or a period or exclamation mark.
    """
    if refusal not in _MISMATCHED:
        return text
    pattern, words = _MISMATCHED[refusal]
    return pattern.sub(lambda m: m.group(1) + words, text)


def _normalized(data: Mapping[str, Any], refusal: str) -> tuple[Mapping[str, Any], list[str]]:
    paragraphs = [
        {**raw, "text": normalize_refusal(str(raw["text"]), refusal)} for raw in data["paragraphs"]
    ]
    unstated = normalize_refusal(str(data["unstated"]), refusal)
    changed = unstated != str(data["unstated"]) or any(
        new["text"] != str(raw["text"])
        for new, raw in zip(paragraphs, data["paragraphs"], strict=True)
    )
    if not changed:
        return data, []
    return {**data, "paragraphs": paragraphs, "unstated": unstated}, [REFUSAL_NORMALIZED]


def unstated_is_refusal(text: str) -> bool:
    """Empty or a stock refusal, ignoring case, spacing and a final period; nothing else."""
    return not text.strip() or " ".join(text.split()).casefold().removesuffix(".") in _REFUSALS


def _paragraph(
    n: int,
    raw: Mapping[str, Any],
    lookup: SpanLookup,
    record: Mapping[str, str] | None,
    question: str,
    problems: list[str],
) -> ReaderParagraph:
    text = strip_markers(str(raw["text"])).strip()
    if not text:
        problems.append(f"paragraph {n} has no text")
    citations: list[Citation] = []
    targets: list[Span] = []
    for cite in raw["cites"]:
        citation, target = _cite(n, cite, lookup, record, problems)
        citations.append(citation)
        targets.extend([target] if target is not None else [])
    if not citations:
        problems.append(
            f"paragraph {n} cites nothing; cite the passage that supports it, "
            "or move what the evidence does not say to unstated"
        )
    numbers = number_gaps(text, [c.quote for c in citations if c.status == "verified"])
    if numbers:
        asked = [x for x in numbers if not number_gaps(x, [question])]
        problems.append(
            f"paragraph {n} states {', '.join(numbers)}, which none of its verified quotes "
            "contains; quote the words that report each number or leave the number out"
            + (
                f"; {', '.join(asked)} comes from the question: to say the source does not "
                "report it, drop that sentence and use the stock refusal in unstated"
                if asked else ""
            )  # fmt: skip
        )
    unquoted = [q for q in direct_quotes(text) if not _quoted(q, targets, lookup)]
    for words in unquoted:
        problems.append(
            f"paragraph {n} puts {words[:80]!r} in quotation marks, but no span it cites "
            "contains those exact words; copy them exactly or drop the quotation marks"
        )
    grounded = (
        bool(text) and bool(citations) and not numbers and not unquoted
        and all(c.status == "verified" for c in citations)
    )  # fmt: skip
    return ReaderParagraph(
        text=text, citations=citations, unsupported_numbers=numbers,
        unverified_quotes=unquoted, grounded=grounded,
    )  # fmt: skip


def _quoted(words: str, targets: Sequence[Span], lookup: SpanLookup) -> bool:
    for target in targets:
        near = (None, None) if target.source_id == _RECORD else lookup.neighbors(target)
        if verify_quote(words, target, near) == "verified":
            return True
    return False


def _cite(
    n: int,
    cite: Mapping[str, Any],
    lookup: SpanLookup,
    record: Mapping[str, str] | None,
    problems: list[str],
) -> tuple[Citation, Span | None]:
    """The checked citation and, once verified, the span or event it quotes."""
    quote = " ".join(str(cite.get("quote") or "").split())
    if len(quote) > MAX_QUOTE:
        problems.append(f"paragraph {n}: a quote is over {MAX_QUOTE} characters; quote less")
        quote = quote[: MAX_QUOTE - 1] + "…"
    span_ref, event_ref = cite.get("span_id"), cite.get("event_id")
    if span_ref:
        return _span_cite(n, str(span_ref), quote, lookup, problems)
    if event_ref:
        return _event_cite(n, str(event_ref), quote, record, problems)
    problems.append(f"paragraph {n}: a citation names neither a span nor an event")
    return Citation(quote=quote, status="missing_span"), None


def _span_cite(
    n: int, ref: str, quote: str, lookup: SpanLookup, problems: list[str]
) -> tuple[Citation, Span | None]:
    span = lookup.resolve(ref)
    if span is None:
        problems.append(f"paragraph {n}: span {ref} does not exist in the source")
        return Citation(span_id=ref, quote=quote, status="missing_span"), None
    status: CitationStatus = (
        verify_quote(quote, span, lookup.neighbors(span)) if quote else "unverified"
    )
    if status != "verified":
        problems.append(
            f"paragraph {n}: the quote {quote[:80]!r} does not occur in {ref}; "
            "quote the span word for word"
        )
    citation = Citation(span_id=span.span_id, quote=quote, status=status)
    return citation, (span if status == "verified" else None)


def _event_cite(
    n: int, ref: str, quote: str, record: Mapping[str, str] | None, problems: list[str]
) -> tuple[Citation, Span | None]:
    if record is None:
        problems.append(f"paragraph {n}: no run record is attached; cite source spans only")
        return Citation(event_id=ref, quote=quote, status="unverified"), None
    text = record.get(ref)
    if text is None:
        problems.append(f"paragraph {n}: event {ref} is not in the record")
        return Citation(event_id=ref, quote=quote, status="unverified"), None
    event = Span(source_id=_RECORD, span_id=ref, seq=0, kind="event", text=text)
    status: CitationStatus = verify_quote(quote, event) if quote else "unverified"
    if status != "verified":
        problems.append(
            f"paragraph {n}: the quote {quote[:80]!r} does not occur in event {ref}; "
            "quote the event word for word"
        )
    citation = Citation(event_id=ref, quote=quote, status=status)
    return citation, (event if status == "verified" else None)
