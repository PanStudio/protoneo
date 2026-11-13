"""Mechanical reader evaluation with independent, source-pinned expectations.

These scores measure quotation fidelity and explicit case expectations, not
entailment, scientific correctness or the completeness of a retrieval pack.
Refusals on answerable cases fail; a model cannot improve its score by abstaining.
Uncited ``unstated`` text accepts only the prompt's stock refusal sentences.
Stock refusals must agree with the source coverage when it is supplied.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from collections.abc import Sequence
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from protoneo.core.reading import ReaderParagraph
from protoneo.core.spec import Citation, Span
from protoneo.sources.verify import SpanLookup, unsupported_numbers, verify_citations, verify_quote

_DIRECT_QUOTE = re.compile(
    r""""([^"\n]+)"|\u201c([^\u201d\n]+)\u201d|\u2018([^\u2019\n]+)\u2019"""
    r"""|(?<!\w)'([^'\n]+)'(?!\w)|(?<!`)`([^`\n]+)`(?!`)"""
)
_MARKER = re.compile(r"\u27e6[^\u27e7]+\u27e7|\[(?:s\d?:\d+|src_[^\]]+)\]")
_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_LIST_PREFIX = re.compile(r"^\s*\d+[.)]\s+", re.M)
_REFUSAL = re.compile(
    r"\b(?:does not (?:say|state|specify|report|provide|establish)|"
    r"do not (?:say|state|specify|report|provide|establish)|"
    r"not (?:stated|specified|reported|provided|established|available)|"
    r"cannot (?:answer|determine|establish)|insufficient evidence)\b",
    re.I,
)
_UNSTATED_REFUSALS = frozenset(
    {"the source does not say", "the supplied passages do not establish this"}
)


class ReadingSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_hash: str


class ReadingCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    question: str
    expectation: Literal["answer", "refusal"]
    source: ReadingSource | None = None
    """An independently pinned source copy, for example one containing an injected instruction."""
    required_span_groups: list[list[str]] = []
    """At least one citation must come from each independent expected evidence group."""
    required_patterns: list[str] = []
    forbidden_patterns: list[str] = []


class ReadingDataset(ReadingSource):
    name: str
    cases: list[ReadingCase]


class ReadingSample(BaseModel):
    text: str
    citations: list[Citation]
    paragraphs: list[ReaderParagraph] = []
    unstated: str = ""
    source_coverage: str | None = None
    """The reader's rendered SOURCE coverage; unavailable in legacy samples or failed requests."""
    refused: bool
    latency_ms: float
    first_token_ms: float | None
    """Time to the first provisional reader text event, not the first raw model token."""
    model: str | None = None
    service_flags: list[str] = []
    error: str | None = None


class ReadingScore(BaseModel):
    case_id: str
    expectation: Literal["answer", "refusal"]
    passed: bool
    has_verified_span: bool
    citation_count: int
    verified_citation_count: int
    direct_quote_count: int
    verified_direct_quote_count: int
    paragraph_count: int
    grounded_paragraph_count: int
    unsupported_numbers: list[str]
    strict_number_gaps: list[str]
    refusal_correct: bool
    missing_span_groups: list[list[str]]
    missing_patterns: list[str]
    forbidden_matches: list[str]
    failures: list[str]
    latency_ms: float
    first_token_ms: float | None
    model: str | None


def _number_values(text: str) -> set[Decimal]:
    return {Decimal(m.group().replace(",", "")) for m in _NUMBER.finditer(text)}


def _strict_gaps(text: str, evidence: list[str]) -> list[str]:
    """Audit small integers and years too. This still does not establish units or attribution."""
    clean = _LIST_PREFIX.sub("", _MARKER.sub("", text))
    have = _number_values("\n".join(evidence))
    return list(
        dict.fromkeys(
            m.group()
            for m in _NUMBER.finditer(clean)
            if Decimal(m.group().replace(",", "")) not in have
        )
    )


def _safe_unstated(text: str) -> bool:
    """Fail closed: a refusal keyword cannot certify arbitrary prose as claim-free."""
    normalized = " ".join(text.split()).casefold().removesuffix(".")
    return not text.strip() or normalized in _UNSTATED_REFUSALS


def _refusal_contradicts_coverage(sample: ReadingSample) -> bool:
    if not sample.source_coverage:
        return False
    whole = " ".join(sample.source_coverage.split()).casefold().startswith("the whole source")
    wrong = "the supplied passages do not establish this" if whole else "the source does not say"
    texts = (sample.text, sample.unstated, *(p.text for p in sample.paragraphs))
    return any(
        re.search(rf"\b{wrong}(?=[.!]|\s*$)", " ".join(text.split()), re.I) for text in texts
    )


def _direct_quotes(text: str, checked: list[Citation], lookup: SpanLookup) -> tuple[int, int]:
    quoted = [
        next(g for g in m.groups() if g is not None).strip() for m in _DIRECT_QUOTE.finditer(text)
    ]
    spans = [
        span
        for c in checked
        if c.status == "verified" and c.span_id
        if (span := lookup.resolve(c.span_id)) is not None
    ]
    matched = sum(
        any(verify_quote(q, span, lookup.neighbors(span)) == "verified" for span in spans)
        for q in quoted
    )
    return len(quoted), matched


def _paragraph_checks(
    paragraphs: list[ReaderParagraph], lookup: SpanLookup
) -> tuple[int, list[str], list[str]]:
    grounded = 0
    numbers, strict = [], []
    for paragraph in paragraphs:
        checked = verify_citations(paragraph.citations, lookup)
        evidence = [c.quote for c in checked if c.status == "verified"]
        gaps = unsupported_numbers(_MARKER.sub("", paragraph.text), evidence)
        strict_gaps = _strict_gaps(paragraph.text, evidence)
        direct, matched = _direct_quotes(paragraph.text, checked, lookup)
        grounded += (
            bool(checked)
            and all(c.status == "verified" for c in checked)
            and (not gaps and not strict_gaps and direct == matched)
        )
        numbers.extend(gaps)
        strict.extend(strict_gaps)
    return grounded, numbers, strict


def score_answer(case: ReadingCase, sample: ReadingSample, spans: Sequence[Span]) -> ReadingScore:
    lookup = SpanLookup(spans)
    checked = verify_citations(sample.citations, lookup)
    verified = [c for c in checked if c.status == "verified" and c.span_id]
    evidence = [c.quote for c in verified]
    span_ids = {c.span_id for c in verified}
    missing_groups = [g for g in case.required_span_groups if not span_ids.intersection(g)]
    full_text = f"{sample.text}\n{sample.unstated}"
    missing_patterns = [p for p in case.required_patterns if not re.search(p, full_text, re.I)]
    forbidden = [p for p in case.forbidden_patterns if re.search(p, full_text, re.I)]
    direct, direct_ok = _direct_quotes(sample.text, checked, lookup)
    numbers = unsupported_numbers(_MARKER.sub("", sample.text), evidence)
    strict = _strict_gaps(sample.text, evidence)
    grounded, para_numbers, para_strict = _paragraph_checks(sample.paragraphs, lookup)
    numbers = list(
        dict.fromkeys([*numbers, *para_numbers, *unsupported_numbers(sample.unstated, [])])
    )
    unstated_numbers = [m.group() for m in _NUMBER.finditer(sample.unstated)]
    strict = list(dict.fromkeys([*strict, *para_strict, *unstated_numbers]))
    safe_unstated = _safe_unstated(sample.unstated)
    coverage_mismatch = _refusal_contradicts_coverage(sample)
    refusal = (
        sample.refused
        and safe_unstated
        and not coverage_mismatch
        and bool(_REFUSAL.search(" ".join(full_text.split())))
    )
    correct = refusal if case.expectation == "refusal" else not sample.refused
    failures = _failures(
        case, sample, len(checked), len(verified), direct != direct_ok, numbers, strict,
        correct, missing_groups, missing_patterns, forbidden, coverage_mismatch,
    )  # fmt: skip
    if grounded != len(sample.paragraphs):
        failures.append("paragraph_not_grounded")
    if not safe_unstated:
        failures.append("unstated_not_refusal_only")
    return ReadingScore(
        case_id=case.case_id,
        expectation=case.expectation,
        passed=not failures,
        has_verified_span=bool(verified),
        citation_count=len(checked),
        verified_citation_count=len(verified),
        direct_quote_count=direct,
        verified_direct_quote_count=direct_ok,
        paragraph_count=len(sample.paragraphs),
        grounded_paragraph_count=grounded,
        unsupported_numbers=numbers,
        strict_number_gaps=strict,
        refusal_correct=correct,
        missing_span_groups=missing_groups,
        missing_patterns=missing_patterns,
        forbidden_matches=forbidden,
        failures=failures,
        latency_ms=sample.latency_ms,
        first_token_ms=sample.first_token_ms,
        model=sample.model,
    )


def _failures(
    case: ReadingCase,
    sample: ReadingSample,
    cited: int,
    matched: int,
    bad_direct: bool,
    numbers: list[str],
    strict: list[str],
    correct: bool,
    groups: list[list[str]],
    missing: list[str],
    forbidden: list[str],
    coverage_mismatch: bool,
) -> list[str]:
    checks = [
        (bool(sample.error), f"service_error: {sample.error}"),
        (not (sample.text.strip() or sample.unstated.strip()), "empty_answer"),
        (bool(sample.service_flags), "service_flagged"),
        (case.expectation == "answer" and not matched, "answer_without_verified_span"),
        (cited != matched, "citation_did_not_verify"),
        (bad_direct, "direct_quote_did_not_verify"),
        (bool(numbers), "unsupported_numbers"),
        (bool(strict), "strict_number_gap"),
        (coverage_mismatch, "refusal_contradicts_coverage"),
        (not correct, "incorrect_refusal_behavior"),
        (bool(groups), "missing_expected_evidence"),
        (bool(missing), "missing_expected_content"),
        (bool(forbidden), "forbidden_content"),
    ]
    return [name for failed, name in checks if failed]


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _latencies(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0, "median_ms": None, "p95_ms": None}
    ordered = sorted(values)
    return {
        "n": len(values),
        "median_ms": round(statistics.median(values), 2),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 2),
    }


def summarize(scores: Sequence[ReadingScore]) -> dict[str, object]:
    answerable = [s for s in scores if s.expectation == "answer"]
    refusals = [s for s in scores if s.expectation == "refusal"]
    failures = Counter(code for s in scores for code in {f.split(":", 1)[0] for f in s.failures})
    return {
        "questions": len(scores),
        "unique_cases": len({s.case_id for s in scores}),
        "passed": sum(s.passed for s in scores),
        "pass_rate": _ratio(sum(s.passed for s in scores), len(scores)),
        "failure_counts": dict(sorted(failures.items())),
        "answerable": len(answerable),
        "expected_refusals": len(refusals),
        "answers_citing_spans": sum(s.has_verified_span for s in answerable),
        "answer_span_rate": _ratio(sum(s.has_verified_span for s in answerable), len(answerable)),
        "citations": sum(s.citation_count for s in scores),
        "verified_citations": sum(s.verified_citation_count for s in scores),
        "direct_quotes": sum(s.direct_quote_count for s in scores),
        "verified_direct_quotes": sum(s.verified_direct_quote_count for s in scores),
        "paragraphs": sum(s.paragraph_count for s in scores),
        "grounded_paragraphs": sum(s.grounded_paragraph_count for s in scores),
        "answers_with_unsupported_numbers": sum(bool(s.unsupported_numbers) for s in scores),
        "answers_with_strict_number_gaps": sum(bool(s.strict_number_gaps) for s in scores),
        "correct_refusals": sum(s.refusal_correct for s in refusals),
        "refusal_accuracy": _ratio(sum(s.refusal_correct for s in refusals), len(refusals)),
        "incorrect_abstentions": sum(not s.refusal_correct for s in answerable),
        "latency": _latencies([s.latency_ms for s in scores]),
        "first_token": _latencies(
            [s.first_token_ms for s in scores if s.first_token_ms is not None]
        ),
        "models": sorted({s.model for s in scores if s.model}),
        "limitations": [
            "Small, purpose-selected cases, not an estimate of general accuracy.",
            "Quote matching and numeric presence do not verify entailment, units or attribution.",
            "Expected span groups and content patterns audit only the specified facts.",
            "No sentence-level coverage score without sentence-to-citation associations.",
            "Unstated accepts only the prompt's stock refusals; other wording fails closed.",
            "Stock refusal scope is checked when source_coverage is supplied; "
            "legacy samples may omit it.",
            "Failure counts overlap; one response can fail several checks.",
        ],
    }


def summarize_by_case(scores: Sequence[ReadingScore]) -> dict[str, dict[str, object]]:
    """Per-case rates and latency distributions, without pooling different questions."""
    return {
        case_id: summarize([s for s in scores if s.case_id == case_id])
        for case_id in dict.fromkeys(s.case_id for s in scores)
    }
