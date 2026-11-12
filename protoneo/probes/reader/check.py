"""The reader's answer contract and its mechanical verification.

The model answers ``{"paragraphs": [{"text", "cites"}], "coverage", "unstated"}``.
``parse_answer`` validates that shape. ``check_answer`` resolves every
citation, verifies each quote against its span (or record event), flags each
paragraph's numbers that no verified evidence contains, and lists the problems
a repair attempt should fix. Nothing here trusts the model's own claims about
verification.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator

from protoneo.core.reading import ReaderParagraph
from protoneo.core.spec import Citation, CitationStatus, Span
from protoneo.probes.report_writer import strip_markers
from protoneo.sources.verify import SpanLookup, unsupported_numbers, verify_quote

__all__ = ["ANSWER_SCHEMA", "FORMAT_RULES", "MAX_QUOTE", "Checked", "check_answer", "parse_answer"]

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
Every paragraph cites at least one passage.
- coverage: "answered" when the evidence answers the whole question, "partial" when it \
answers part of it, "not_stated" when it answers none of it (paragraphs may then be empty).
- unstated: what the question asks that the evidence does not say, in a sentence or two; \
empty when nothing is missing. A refusal belongs here, not in a paragraph."""

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")
_VALIDATOR = Draft202012Validator(ANSWER_SCHEMA)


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


def check_answer(
    data: Mapping[str, Any], lookup: SpanLookup, record: Mapping[str, str] | None
) -> Checked:
    """Verified paragraphs and the problems a repair attempt should fix.

    ``record`` maps the bound run's event ids to their text; ``None`` means the
    conversation has no run, so event citations cannot verify.
    """
    problems: list[str] = []
    paragraphs = [
        _paragraph(n, raw, lookup, record, problems)
        for n, raw in enumerate(data["paragraphs"], start=1)
    ]
    coverage = str(data["coverage"])
    if coverage != "not_stated" and not paragraphs:
        problems.append(f'coverage is "{coverage}" but there are no paragraphs')
    return Checked(paragraphs, coverage, str(data["unstated"]).strip(), problems)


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
    evidence: list[str] = []
    for cite in raw["cites"]:
        citation, support = _cite(n, cite, lookup, record, problems)
        citations.append(citation)
        evidence.extend(support)
    if not citations:
        problems.append(
            f"paragraph {n} cites nothing; cite the passage that supports it, "
            "or move what the evidence does not say to unstated"
        )
    numbers = unsupported_numbers(text, evidence)
    if numbers:
        problems.append(
            f"paragraph {n} states {', '.join(numbers)}, which no verified quote or cited "
            "span contains; quote the passage that reports it or leave the number out"
        )
    grounded = bool(citations) and not numbers and all(c.status == "verified" for c in citations)
    return ReaderParagraph(
        text=text, citations=citations, unsupported_numbers=numbers, grounded=grounded
    )


def _cite(
    n: int,
    cite: Mapping[str, Any],
    lookup: SpanLookup,
    record: Mapping[str, str] | None,
    problems: list[str],
) -> tuple[Citation, list[str]]:
    """The checked citation and the evidence texts it contributes once verified."""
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
    return Citation(quote=quote, status="missing_span"), []


def _span_cite(
    n: int, ref: str, quote: str, lookup: SpanLookup, problems: list[str]
) -> tuple[Citation, list[str]]:
    span = lookup.resolve(ref)
    if span is None:
        problems.append(f"paragraph {n}: span {ref} does not exist in the source")
        return Citation(span_id=ref, quote=quote, status="missing_span"), []
    status: CitationStatus = (
        verify_quote(quote, span, lookup.neighbors(span)) if quote else "unverified"
    )
    if status != "verified":
        problems.append(
            f"paragraph {n}: the quote {quote[:80]!r} does not occur in {ref}; "
            "quote the span word for word"
        )
    citation = Citation(span_id=span.span_id, quote=quote, status=status)
    return citation, ([quote, span.text] if status == "verified" else [])


def _event_cite(
    n: int, ref: str, quote: str, record: Mapping[str, str] | None, problems: list[str]
) -> tuple[Citation, list[str]]:
    if record is None:
        problems.append(f"paragraph {n}: no run record is attached; cite source spans only")
        return Citation(event_id=ref, quote=quote, status="unverified"), []
    text = record.get(ref)
    if text is None:
        problems.append(f"paragraph {n}: event {ref} is not in the record")
        return Citation(event_id=ref, quote=quote, status="unverified"), []
    status: CitationStatus = "verified"
    if quote:
        event = Span(source_id="record", span_id=ref, seq=0, kind="event", text=text)
        status = verify_quote(quote, event)
    if status != "verified":
        problems.append(f"paragraph {n}: the quote {quote[:80]!r} does not occur in event {ref}")
    citation = Citation(event_id=ref, quote=quote, status=status)
    return citation, ([quote or text] if status == "verified" else [])
