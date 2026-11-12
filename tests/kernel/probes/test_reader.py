"""Reader pieces without a server: streamed paragraph text, answer checks, prompt choices."""

from __future__ import annotations

import json

from protoneo.core.reading import Anchor
from protoneo.core.spec import Span
from protoneo.probes.reader.check import check_answer, parse_answer
from protoneo.probes.reader.prompt import load_rules, named_spans, question_text
from protoneo.probes.reader.stream import ParagraphStream
from protoneo.sources.verify import SpanLookup

SPANS = [
    Span(source_id="src", span_id="src:s0", seq=0, kind="heading", text="# 3 Results"),
    Span(source_id="src", span_id="src:s1", seq=1, kind="paragraph",
         text="Throughput rose to 412 operations per second on eight nodes."),
    Span(source_id="src", span_id="src:s2", seq=2, kind="caption",
         text="Figure 2: Throughput against node count."),
    Span(source_id="src", span_id="src:s3", seq=3, kind="paragraph",
         text="Figure 2 shows the scaling trend."),
]  # fmt: skip


def _feed(text: str, size: int) -> dict[int, str]:
    stream, out = ParagraphStream(), {}
    for i in range(0, len(text), size):
        for paragraph, piece in stream.feed(text[i : i + size]):
            out[paragraph] = out.get(paragraph, "") + piece
    return out


def test_stream_yields_only_paragraph_text_at_any_chunking() -> None:
    answer = {
        "coverage": "answered",
        "paragraphs": [
            {"cites": [{"span_id": "s:1", "event_id": None, "quote": "not \"text\""}],
             "text": "First \"quoted\" line\nwith a tab\tand é 𝄞."},
            {"text": "Second, after {braces} and [brackets].", "cites": []},
        ],
        "unstated": "text that is not a paragraph",
    }  # fmt: skip
    raw = json.dumps(answer, indent=1)
    expected = {0: answer["paragraphs"][0]["text"], 1: answer["paragraphs"][1]["text"]}
    for size in (1, 2, 3, 7, len(raw)):
        assert _feed(raw, size) == expected
    assert _feed(json.dumps(answer, ensure_ascii=True), 5) == expected


def test_check_flags_unverified_quotes_numbers_and_missing_spans() -> None:
    data, problems = parse_answer(json.dumps({
        "paragraphs": [
            {"text": "Throughput reached 412 operations per second ⟦s:1⟧.",
             "cites": [{"span_id": "s:1", "event_id": None, "quote": "rose to 412 operations"}]},
            {"text": "It reached 500 on sixteen nodes.",
             "cites": [{"span_id": "s:1", "event_id": None, "quote": "rose to 500"}]},
            {"text": "It also used less memory.",
             "cites": [{"span_id": "s:9", "event_id": None, "quote": "less memory"}]},
            {"text": "Uncited claim.", "cites": []},
            {"text": "The panel agreed.",
             "cites": [{"span_id": None, "event_id": "e4", "quote": "agreed"}]},
        ],
        "coverage": "answered", "unstated": "",
    }))  # fmt: skip
    assert problems == [] and data is not None
    checked = check_answer(data, SpanLookup(SPANS), None)
    first, second, third, fourth, fifth = checked.paragraphs
    assert first.text == "Throughput reached 412 operations per second."
    assert first.grounded and first.citations[0].span_id == "src:s1"
    assert first.citations[0].status == "verified"
    assert second.citations[0].status == "unverified" and second.unsupported_numbers == ["500"]
    assert third.citations[0].status == "missing_span" and not third.grounded
    assert not fourth.grounded and fourth.citations == []
    assert fifth.citations[0].status == "unverified"
    joined = "\n".join(checked.problems)
    for needle in ("does not occur in s:1", "states 500", "s:9 does not exist",
                   "paragraph 4 cites nothing", "no run record"):  # fmt: skip
        assert needle in joined

    record = check_answer(data, SpanLookup(SPANS), {"e4": "The panel agreed on scaling."})
    assert record.paragraphs[4].grounded


def test_parse_rejects_contract_breaks() -> None:
    assert parse_answer("not json")[0] is None
    data, problems = parse_answer('```json\n{"paragraphs": [], "coverage": "maybe"}\n```')
    assert data is None and any("coverage" in p for p in problems)
    data, _ = parse_answer('{"paragraphs": [], "coverage": "answered", "unstated": ""}')
    assert data is not None
    assert check_answer(data, SpanLookup(SPANS), None).problems == [
        'coverage is "answered" but there are no paragraphs'
    ]


def test_named_spans_prefer_captions_and_headings() -> None:
    assert named_spans(SPANS, "What does fig. 2 show in Section 3?") == [SPANS[2], SPANS[0]]
    text = question_text("Why?", Anchor(span_ids=["src:s1"], quote="412"), [SPANS[1]])
    assert "⟦s:1⟧ Throughput rose" in text and 'Selected text: "412"' in text


def test_rules_fall_back_when_no_file_exists(tmp_path: object) -> None:
    from pathlib import Path

    assert "supplied source" in load_rules([Path("/nonexistent/reader.md")])
