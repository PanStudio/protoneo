"""Citation verification (§8.7): the quote table, citation statuses and fixture ground truth."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from protoneo.core.spec import Citation, Span
from protoneo.sources.segment import assemble, segment_markdown
from protoneo.sources.verify import (
    SpanLookup,
    event_verification,
    unsupported_numbers,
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


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("in shuffled order,", "verified"),
        ('("in shuffled order.")', "verified"),
        (" :in shuffled order!? ", "verified"),
        ("... in shuffled order; all 480 windows completed.", "verified"),
        ("in shuffled, order", "unverified"),
        ("all 480.", "verified"),
        ("all 48.", "unverified"),
        ("rate was 41.", "unverified"),
        ("2 ms", "unverified"),
    ],
)
def test_edge_punctuation_is_trimmed_but_interior_and_numbers_count(
    quote: str, expected: str
) -> None:
    span = _span(
        0,
        "Runs alternated active and idle controls in shuffled order; all 480 windows "
        "completed. The rate was 41,000 events/s at 41.2 ms.",
    )
    assert verify_quote(quote, span) == expected


def test_window_tolerates_small_differences_but_not_rewording() -> None:
    span = _span(0, "the flush daemon drains every aggregation buffer to the file system in order")
    near = "the flush daemon drains each aggregation buffer to the file system in order"
    assert verify_quote(near, span) == "verified"
    assert verify_quote("the daemon never drains any buffer", span) == "unverified"


@pytest.mark.parametrize(
    ("said", "written"),
    [
        ("faster", "slower"),
        ("higher", "lower"),
        ("outperforms", "underperforms"),
        ("increases", "decreases"),
        ("better", "worse"),
        ("before", "after"),
        ("always", "rarely"),
        ("most", "few"),
    ],
)
def test_a_word_that_turns_the_claim_around_is_not_a_small_difference(
    said: str, written: str
) -> None:
    text = "across the nine tested configurations the cache makes {} the reads under contention"
    span = _span(0, text.format(written))
    assert verify_quote(text.format(said), span) == "unverified"
    assert verify_quote(text.format(written), span) == "verified"


def test_quotes_match_extracted_number_and_subscript_spacing() -> None:
    span = _span(
        0,
        "The sweep ran on a 10 . 75 GiB slice and reached 4 . 1 × the baseline. We measure "
        "the end-to-end time T e2e with a loop calibrated to T comp ≈ T comm .",
    )
    assert verify_quote("The sweep ran on a 10.75 GiB slice", span) == "verified"
    assert verify_quote("4.1×", span) == "verified"
    assert verify_quote("the end-to-end time T_e2e with a loop calibrated to T_comp", span) == (
        "verified"
    )
    assert verify_quote("The sweep ran on a 10.76 GiB slice", span) == "unverified"
    assert verify_quote("4.2×", span) == "unverified"


def test_a_decimal_range_reads_as_the_parse_that_lost_its_dash_prints_it() -> None:
    span = _span(0, "BFQ pays for it twice: deprioritization lengthens merges 2.44.7 × in all.")
    assert verify_quote("deprioritization lengthens merges 2.4-4.7 × in all", span) == "verified"
    assert verify_quote("deprioritization lengthens merges 2.4–4.8 × in all", span) == "unverified"


@pytest.mark.parametrize(
    ("quote", "text"),
    [
        ("latency ranged from 2.44-4.7 ms", "latency ranged from 2.4-44.7 ms across runs"),
        ("accuracy of 1.25-2.5 percent", "accuracy of 1.2–52.5 percent"),
        ("2.44-4.7", "values 2.4-44.7 seen"),
    ],
)
def test_a_source_that_kept_its_dash_holds_the_quote_to_the_same_range(
    quote: str, text: str
) -> None:
    assert verify_quote(quote, _span(0, text)) == "unverified"


def test_a_range_with_its_dash_still_matches_a_source_that_spaces_its_separators() -> None:
    span = _span(0, "merges took 2 . 4-4 . 7 × longer on a 10 . 75 GiB slice")
    assert verify_quote("merges took 2.4-4.7 × longer on a 10.75 GiB slice", span) == "verified"
    assert verify_quote("merges took 2.44-4.7 × longer on a 10.75 GiB slice", span) == (
        "unverified"
    )


@pytest.mark.parametrize(
    ("quote", "text"),
    [
        ("latency changed by -12.5% under load", "latency changed by 12.5% under load"),
        ("latency changed by 12.5% under load", "latency changed by −12.5% under load"),
        ("12.5%", "latency changed by −12.5% under load"),
        ("the gap was −0.3 points on average", "the gap was 0.3 points on average (n = 9)"),
    ],
)
def test_a_minus_sign_is_part_of_the_number(quote: str, text: str) -> None:
    assert verify_quote(quote, _span(0, text)) == "unverified"


@pytest.mark.parametrize(
    ("quote", "text"),
    [
        ("latency changed by −12.5% under load", "latency changed by -12.5% under load"),
        ("the cost stayed within -0.3 % to +6.0 %", "the cost stayed within -0 . 3 % to +6 . 0 %"),
        ("the ratio drops to 62-64% here", "the ratio drops to 62 -64% here"),
        ("reduces latency by 2.7-3.1 ×", "reduces latency by 2 . 7 -3 . 1 ×"),
        ("4.7 ms", "merges took 2.4-4.7 ms"),
        ("stream at 93 GBs -1 , while", "all stream at 93 GBs -1 , while pinned memory"),
        ("the gap was −0.3 points on average", "the gap was − 0.3 points on average"),
    ],
)
def test_ranges_exponents_and_spaced_minus_signs_still_verify(quote: str, text: str) -> None:
    assert verify_quote(quote, _span(0, text)) == "verified"


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("BFQ is slow ... Kyber reduces tail latency", "verified"),
        ("BFQ … every workload", "verified"),
        ("reduces tail latency for every workload ... BFQ", "unverified"),
        ("Kyber reduces tail latency ... BFQ is slow under merges", "unverified"),
        ("slow under merges ... slow under merges", "unverified"),
    ],
)
def test_an_ellipsis_keeps_the_fragments_in_the_order_the_source_has_them(
    quote: str, expected: str
) -> None:
    span = _span(0, "BFQ is slow under merges. Kyber reduces tail latency for every workload.")
    assert verify_quote(quote, span) == expected


def test_running_text_reads_on_past_a_figure_set_into_it() -> None:
    texts = [
        ("paragraph", "Agents debate in three roles, a proposer advancing a position, a reviewer"),
        ("figure", "[Figure description] A flowchart of the discovery loop."),
        ("caption", "Fig. 3. Multi-agent orchestration."),
        ("paragraph", "attempting to falsify it, and a referee ruling, with scientists posting."),
    ]
    spans = [
        Span(source_id="src", span_id=f"src-{i}", seq=i, kind=kind, text=text)
        for i, (kind, text) in enumerate(texts)
    ]
    lookup = SpanLookup(spans)
    quote = "a proposer advancing a position, a reviewer attempting to falsify it, and a referee"
    assert verify_quote(quote, spans[0], lookup.neighbors(spans[0])) == "verified"
    assert verify_quote(quote, spans[3], lookup.neighbors(spans[3])) == "verified"
    # A figure's neighbours are what sits beside it.
    assert lookup.neighbors(spans[1]) == (spans[0], spans[2])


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


def test_a_quote_cited_at_the_wrong_span_moves_to_the_span_that_holds_it() -> None:
    moved, short, invented = verify_citations(
        [
            Citation(span_id="src-3", quote="71% of writes are not aligned to the stripe unit"),
            Citation(span_id="src-3", quote="47 KiB"),
            Citation(span_id="src-3", quote="71% of writes are always aligned to the stripe unit"),
        ],
        LOOKUP,
    )
    assert (moved.span_id, moved.status) == ("src-1", "verified")
    assert (short.span_id, short.status) == ("src-3", "unverified")
    assert (invented.span_id, invented.status) == ("src-3", "unverified")


def test_a_moved_quote_goes_to_the_nearest_span_that_holds_it() -> None:
    held = "The scheduler drains every queue before it admits a new batch of jobs."
    filler = [f"Paragraph {n} says nothing about scheduling at all." for n in range(7)]
    spans = [_span(i, held if i in (1, 6) else filler[i]) for i in range(7)]
    lookup = SpanLookup(spans)
    [early] = verify_citations([Citation(span_id="src-3", quote=held)], lookup)
    [late] = verify_citations([Citation(span_id="src-4", quote=held)], lookup)
    assert (early.span_id, early.status) == ("src-1", "verified")
    assert (late.span_id, late.status) == ("src-6", "verified")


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


def _markdown_spans(path: Path) -> list[Span]:
    spans, _ = assemble(path.stem, segment_markdown(path.read_text(encoding="utf-8")))
    return spans


@pytest.mark.parametrize("truth_path", sorted(FIXTURES.glob("*.truth.yaml")), ids=lambda p: p.name)
def test_fixture_truth_quotes_verify(truth_path: Path) -> None:
    truth = yaml.safe_load(truth_path.read_text(encoding="utf-8"))
    spans = _markdown_spans(FIXTURES / truth["source"])
    lookup = SpanLookup(spans)
    quotes = [q for item in truth["defects"] + truth["strengths"] for q in item["quotes"]]
    missing = [
        q
        for q in quotes
        if not any(verify_quote(q, s, lookup.neighbors(s)) == "verified" for s in spans)
    ]
    assert not missing


CLAUSES = _span(
    0,
    "Under the mixed workload, the aggregation layer does not reduce tail latency, "
    "and the 99th percentile stays at 412 ms for every stripe count we measured.",
)


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        (
            "the aggregation layer does not reduce tail latency, and the 99th percentile "
            "stays at 412 ms for every stripe count",
            "verified",
        ),
        (
            "the aggregation layer does reduce tail latency, and the 99th percentile "
            "stays at 412 ms for every stripe count",
            "unverified",
        ),
        (
            "the aggregation layer doesn't reduce tail latency, and the 99th percentile "
            "stays at 412 ms for every stripe count",
            "verified",
        ),
        (
            "the aggregation layer does not reduce tail latency, and the 99th percentile "
            "stays at 312 ms for every stripe count",
            "unverified",
        ),
        (
            "the 99th percentile stays at 412 ms for every stripe count, and the "
            "aggregation layer does not reduce tail latency",
            "unverified",
        ),
        (
            "the aggre-\ngation layer does  not reduce tail latency, and the 99th\n"
            "percentile stays at 412 ms for each stripe count",
            "verified",
        ),
        ("the aggregation layer does not reduce ... stays at 412 ms", "verified"),
    ],
    ids=[
        "exact",
        "dropped negation",
        "contracted negation",
        "changed number",
        "reordered clauses",
        "hyphenation, whitespace and one word changed",
        "ellipsis",
    ],
)
def test_ordered_alignment_and_critical_tokens(quote: str, expected: str) -> None:
    assert verify_quote(quote, CLAUSES) == expected


def test_substring_cannot_drop_a_negation_prefix() -> None:
    span = _span(0, "The scheduler never drains the buffer before the barrier completes.")
    assert verify_quote("ever drains the buffer before the barrier", span) == "unverified"


def test_unsupported_numbers() -> None:
    claim = "Section 4.2 and Table 3 show the cache cuts misses by 37% over 1,024 nodes."
    assert unsupported_numbers(claim, ["misses fall by 37% on 1024 nodes"]) == []
    assert unsupported_numbers(claim, ["misses fall by 27% on 1024 nodes"]) == ["37%"]
    assert unsupported_numbers("a 3.0 ms stall in 2021", ["the stall is 3 ms"]) == []


def test_unsupported_numbers_reads_spaced_separators() -> None:
    evidence = ["an excess of E = 67 , 878 messages; the ratio was 95 . 6% and 4 . 1 ×"]
    claim = "The excess of 67,878 messages, a 95.6% ratio and a 4.1x gap"
    assert unsupported_numbers(claim, evidence) == []
    assert unsupported_numbers("an excess of 69,878 messages", evidence) == ["69,878"]
    lists = ["sizes of 10, 100, and 500 nodes"]
    assert unsupported_numbers("at 100 nodes", lists) == []
    assert unsupported_numbers("at 10,100 nodes", lists) == ["10,100"]


def test_unsupported_numbers_reads_thin_spaced_thousands() -> None:
    evidence = ["is worse still at 53 253 ns ( 44 × ) against 28  558 msg / sec"]
    assert unsupported_numbers("costs 53,253 ns (44×) and 28,558 msg/sec", evidence) == []
    assert unsupported_numbers("costs 53,254 ns", evidence) == ["53,254 ns"]
    assert unsupported_numbers("at 10,250 threads", ["levels (1 5 10 250 500 threads)"]) == [
        "10,250"
    ]


def test_unsupported_numbers_reads_superscripts_as_exponents() -> None:
    claim = "cuts time by 15.8% for blocks of 4³, 8³ and 16³ and errs by 10⁻³ s"
    assert unsupported_numbers(claim, ["by 15.8% for blocks of 4 3 , 8 3 and 16 3"]) == []
    assert unsupported_numbers("a 163 ms stall", ["blocks of 16³"]) == ["163 ms"]


def test_unsupported_numbers_reads_a_merged_range_only_as_stated() -> None:
    evidence = ["decreases from 887-928 µ s with OpenMPI to 8.710.6 µ s with DPA"]
    assert unsupported_numbers("from 887–928 µs to 8.7–10.6 µs", evidence) == []
    assert unsupported_numbers("to 8.7 ms", evidence) == ["8.7 ms"]
    assert unsupported_numbers("from 2.44–4.7 ms", ["ranged from 2.4-44.7 ms"]) == [
        "2.44",
        "4.7 ms",
    ]
