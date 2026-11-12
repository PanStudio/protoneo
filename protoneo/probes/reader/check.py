"""The reader's answer contract and its mechanical verification.

The model answers ``{"paragraphs": [{"text", "cites"}], "coverage", "unstated"}``.
``parse_answer`` validates that shape. ``check_answer`` resolves every
citation, verifies each quote against its span (or record event), and checks
each paragraph on its own evidence: every number in its text, small integers
and years included, must occur in one of its verified quotes, and words it puts
in quotation marks must occur in a span it cites. These match the checks of
protoneo/eval/reading.py, so an answer the service calls grounded passes them.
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
    "ANSWER_SCHEMA", "FORMAT_RULES", "MAX_QUOTE", "Checked", "check_answer", "direct_quotes",
    "number_gaps", "parse_answer",
]  # fmt: skip

MAX_QUOTE = 600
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
- unstated: what the question asks that the evidence does not say, in a sentence or two, \
each sentence a refusal such as "The source does not say ..." or "The supplied passages do \
not establish ...". It holds no claims and no numbers beyond those in the question; anything \
the evidence does say belongs in a cited paragraph. Empty only when coverage is "answered"."""

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")
_VALIDATOR = Draft202012Validator(ANSWER_SCHEMA)
_RECORD = "record"
# The same refusal, number, list-prefix and quotation patterns as protoneo/eval/reading.py.
_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_LIST_PREFIX = re.compile(r"^\s*\d+[.)]\s+", re.M)
_REFUSAL = re.compile(
    r"\b(?:does not (?:say|state|specify|report|provide|establish)|"
    r"do not (?:say|state|specify|report|provide|establish)|"
    r"not (?:stated|specified|reported|provided|established|available)|"
    r"cannot (?:answer|determine|establish)|insufficient evidence)\b",
    re.I,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[\"\u201c(]?[A-Z])")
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

    @property
    def grounded(self) -> bool:
        return not self.problems and all(p.grounded for p in self.paragraphs)


def check_answer(
    data: Mapping[str, Any],
    lookup: SpanLookup,
    record: Mapping[str, str] | None,
    question: str = "",
) -> Checked:
    """Verified paragraphs and the problems a repair attempt should fix.

    ``record`` maps the bound run's event ids to their text; ``None`` means the
    conversation has no run, so event citations cannot verify. Numbers in
    ``question`` may be repeated in ``unstated`` to name what is missing.
    """
    problems: list[str] = []
    paragraphs = [
        _paragraph(n, raw, lookup, record, problems)
        for n, raw in enumerate(data["paragraphs"], start=1)
    ]
    coverage, unstated = str(data["coverage"]), " ".join(str(data["unstated"]).split())
    if coverage != "not_stated" and not paragraphs:
        problems.append(f'coverage is "{coverage}" but there are no paragraphs')
    _check_unstated(unstated, coverage, bool(paragraphs), question, problems)
    return Checked(paragraphs, coverage, unstated, problems)


def _check_unstated(
    unstated: str, coverage: str, answered: bool, question: str, problems: list[str]
) -> None:
    """``unstated`` may only name what the evidence does not say: no claims, no new numbers."""
    if not unstated:
        if not answered:
            problems.append(
                'the answer is empty; say in unstated what the evidence does not say, for '
                'example "The source does not say ..."'
            )
        elif coverage != "answered":
            problems.append(f'coverage is "{coverage}" but unstated does not name what is missing')
        return
    numbers = number_gaps(unstated, [question])
    if numbers:
        problems.append(
            f"unstated states {', '.join(numbers)}; unstated names only what the evidence does "
            "not say, so leave numbers out of it or cite them in a paragraph"
        )
    for sentence in [s for s in _SENTENCE.split(unstated) if not _REFUSAL.search(s)][:3]:
        problems.append(
            f"unstated says {sentence[:80]!r}, which is not a statement of what the evidence "
            'does not say; begin it "The source does not say" or move the claim into a cited '
            "paragraph"
        )


def _paragraph(
    n: int,
    raw: Mapping[str, Any],
    lookup: SpanLookup,
    record: Mapping[str, str] | None,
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
        problems.append(
            f"paragraph {n} states {', '.join(numbers)}, which none of its verified quotes "
            "contains; quote the words that report each number or leave the number out"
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
