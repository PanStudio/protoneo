"""Citation verification (§8.7): the quote table, citation statuses and fixture ground truth."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from protoneo.core.spec import Citation, Span
from protoneo.sources.verify import (
    SpanLookup,
    event_verification,
    verify_citations,
    verify_quote,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "sources"

S0 = (
    "Quillstone buffers check-\npoint writes in compute-node memory and "
    "flushes them through a per-node daemon."
)
S1 = "The median write size is 47 KiB, and 71% of writes are not aligned to the stripe unit."
S2 = "| 64 | 41.2 | 98.7 | 2.40x |"
S3 = (
    "We ran each con\N{LATIN SMALL LIGATURE FI}guration once and report "
    "the \N{SOFT HYPHEN}single mea- surement, without **any** variance."
)


def _span(seq: int, text: str, source: str = "src") -> Span:
    return Span(source_id=source, span_id=f"{source}-{seq}", seq=seq, kind="para", text=text)


SPANS = [_span(i, text) for i, text in enumerate([S0, S1, S2, S3])]
LOOKUP = SpanLookup(SPANS)

QUOTE_TABLE = [
    ("exact", "Quillstone buffers check-\npoint writes", 0, "verified"),
    ("hyphenated line break", "buffers checkpoint writes in compute-node memory", 0, "verified"),
    ("quote marks added by the model", "the median write size is “47 KiB”", 1, "verified"),
    ("curly apostrophe", "writes are not aligned to the stripe unit’", 1, "verified"),
    (
        "ligature, soft hyphen, emphasis",
        "each configuration once and report the single measurement",
        3,
        "verified",
    ),
    (
        "paraphrase",
        "Quillstone keeps its writes in RAM and later sends them to storage",
        0,
        "unverified",
    ),
    (
        "across two spans",
        "flushes them through a per-node daemon. The median write size is 47 KiB",
        0,
        "verified",
    ),
    (
        "across two spans cited at the second",
        "per-node daemon. The median write size",
        1,
        "verified",
    ),
    ("2-token number exact", "2.40x", 2, "verified"),
    ("2-token number near miss", "2.41x", 2, "unverified"),
    ("2-token number with unit", "47 KiB", 1, "verified"),
    ("2-token number, wrong unit", "47 MiB", 1, "unverified"),
    ("short quote inside a longer number", "1.2", 2, "unverified"),
    ("wrong span", "71% of writes are not aligned to the stripe unit", 3, "unverified"),
    (
        "ellipsis gap",
        "The median write size is 47 KiB … not aligned to the stripe unit",
        1,
        "verified",
    ),
    (
        "ellipsis with invented fragment",
        "The median write size is 47 KiB ... all writes are always aligned",
        1,
        "unverified",
    ),
    ("empty quote", "", 0, "unverified"),
]


@pytest.mark.parametrize(
    ("quote", "seq", "expected"),
    [row[1:] for row in QUOTE_TABLE],
    ids=[row[0] for row in QUOTE_TABLE],
)
def test_quote_table(quote: str, seq: int, expected: str) -> None:
    span = SPANS[seq]
    assert verify_quote(quote, span, LOOKUP.neighbors(span)) == expected


def test_curly_quotes_match_straight_quotes() -> None:
    span = _span(0, 'The design is "stripe-aligned" and it\'s fast.')
    assert verify_quote("“stripe‐aligned” and it’s fast", span) == "verified"


def test_window_tolerates_small_differences_but_not_rewording() -> None:
    span = _span(0, "the flush daemon drains every aggregation buffer to the file system in order")
    near = "the flush daemon drains each aggregation buffer to the file system in order"
    assert verify_quote(near, span) == "verified"
    assert verify_quote("the daemon never drains any buffer", span) == "unverified"


def test_verify_citations_statuses() -> None:
    citations = [
        Citation(span_id="s:1", quote="71% of writes are not aligned"),
        Citation(span_id="src-2", quote="98.7"),
        Citation(span_id="1", quote="a sentence that is not there at all"),
        Citation(span_id="s:99", quote="anything"),
        Citation(span_id="src-0", quote=""),
        Citation(event_id="e3"),
        Citation(event_id="e9"),
        Citation(),
    ]
    checked = verify_citations(citations, LOOKUP, event_exists=lambda e: e == "e3")
    assert [c.status for c in checked] == [
        "verified",
        "verified",
        "unverified",
        "missing_span",
        "unverified",
        "verified",
        "unverified",
        "missing_span",
    ]
    assert checked[0].span_id == "src-1"
    unchecked = verify_citations([Citation(event_id="e3")], LOOKUP)
    assert unchecked[0].status == "not_checked"


def test_multi_source_refs_need_a_source_index() -> None:
    lookup = SpanLookup(
        [_span(0, "alpha beta gamma delta", "a"), _span(0, "one two three four", "b")]
    )
    assert [
        c.status
        for c in verify_citations(
            [
                Citation(span_id="s2:0", quote="two three"),
                Citation(span_id="s1:0", quote="two three"),
                Citation(span_id="s:0", quote="alpha"),
            ],
            lookup,
        )
    ] == ["verified", "unverified", "missing_span"]


@pytest.mark.parametrize(
    ("kind", "statuses", "expected"),
    [
        ("claim", ["verified", "verified"], "verified"),
        ("evidence", ["verified", "unverified"], "partially_verified"),
        ("challenge", ["unverified", "missing_span"], "unverified"),
        ("answer", [], "uncited"),
        ("correction", [], "uncited"),
        ("note", [], "not_applicable"),
        ("stance", [], "not_applicable"),
        ("support", ["verified"], "verified"),
    ],
)
def test_event_verification(kind: str, statuses: list[str], expected: str) -> None:
    citations = [Citation(span_id="x", quote="q", status=s) for s in statuses]  # type: ignore[arg-type]
    assert event_verification(kind, citations) == expected


def _paragraph_spans(path: Path) -> list[Span]:
    """Stand-in for S1.05 segmentation: one span per blank-line separated block."""
    blocks = [b.strip() for b in path.read_text(encoding="utf-8").split("\n\n") if b.strip()]
    return [
        Span(
            source_id=path.stem,
            span_id=f"{path.stem}:{i}",
            seq=i,
            kind="heading" if block.startswith("#") else "para",
            text=block,
        )
        for i, block in enumerate(blocks)
    ]


@pytest.mark.parametrize("truth_path", sorted(FIXTURES.glob("*.truth.yaml")), ids=lambda p: p.name)
def test_fixture_truth_quotes_verify(truth_path: Path) -> None:
    truth = yaml.safe_load(truth_path.read_text(encoding="utf-8"))
    spans = _paragraph_spans(FIXTURES / truth["source"])
    lookup = SpanLookup(spans)
    quotes = [q for item in truth["defects"] + truth["strengths"] for q in item["quotes"]]
    missing = [
        q
        for q in quotes
        if not any(verify_quote(q, s, lookup.neighbors(s)) == "verified" for s in spans)
    ]
    assert not missing
