"""Reader pieces without a server: streamed paragraph text, answer checks, prompt choices."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from protoneo.core.errors import ContextBudgetExceeded
from protoneo.core.reading import Anchor, ReaderExchange
from protoneo.core.spec import InferenceParams, Span
from protoneo.eval.reading import ReadingCase, ReadingSample, score_answer
from protoneo.llm.lineup import ModelBinding
from protoneo.llm.types import ChatMessage
from protoneo.probes.reader.check import (
    FULL_REFUSAL,
    PACK_REFUSAL,
    REFUSAL_NORMALIZED,
    Checked,
    check_answer,
    parse_answer,
)
from protoneo.probes.reader.prompt import build_prompt, load_rules, named_spans, question_text
from protoneo.probes.reader.stream import ParagraphStream
from protoneo.sources.render import estimate_tokens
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


def _feed(text: str, size: int) -> tuple[dict[int, str], list[str]]:
    stream, out, unstated = ParagraphStream(), {}, []
    for i in range(0, len(text), size):
        for paragraph, piece in stream.feed(text[i : i + size]):
            out[paragraph] = out.get(paragraph, "") + piece
        if (closed := stream.take_unstated()) is not None:
            unstated.append(closed)
    return out, unstated


def test_stream_yields_paragraph_text_and_the_whole_unstated_at_any_chunking() -> None:
    answer = {
        "coverage": "answered",
        "paragraphs": [
            {"cites": [{"span_id": "s:1", "event_id": None, "quote": "not \"text\""}],
             "text": "First \"quoted\" line\nwith a tab\tand é 𝄞.", "unstated": "nested"},
            {"text": "Second, after {braces} and [brackets].", "cites": []},
        ],
        "unstated": "The source does not say \"why\" 𝄞.",
    }  # fmt: skip
    raw = json.dumps(answer, indent=1)
    expected = {0: answer["paragraphs"][0]["text"], 1: answer["paragraphs"][1]["text"]}
    for size in (1, 2, 3, 7, len(raw)):
        assert _feed(raw, size) == (expected, [answer["unstated"]])
    assert _feed(json.dumps(answer, ensure_ascii=True), 5) == (expected, [answer["unstated"]])


def test_stream_reads_a_turns_events_and_counts_restarts() -> None:
    turn = json.dumps({"events": [
        {"kind": "answer", "citations": [{"quote": "x"}], "text": "Because \"n\" is 3."},
        {"kind": "note", "text": "Second."},
    ]})  # fmt: skip
    stream, out = ParagraphStream(items="events"), {}
    for i in range(0, len(turn), 4):
        for index, piece in stream.feed(turn[i : i + 4]):
            out[index] = out.get(index, "") + piece
    assert out == {0: 'Because "n" is 3.', 1: "Second."}
    assert stream.roots == 1
    stream.feed(turn[:9])
    assert stream.roots == 2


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


@pytest.mark.parametrize(
    ("text", "quote", "grounded"),
    [
        ("Throughput rose to 412 operations per second on eight nodes.",
         "Throughput rose to 412 operations per second", True),
        ("Section 3 reports 412 operations per second.", "rose to 412 operations", False),
        ('Throughput "climbed sharply" to 412 operations.', "rose to 412 operations", False),
        ('Throughput "rose to 412" on eight nodes.', "rose to 412 operations", True),
        ('Throughput "rose to 412," on eight nodes.', "rose to 412 operations", True),
        ("Throughput rose to 412 on eight nodes.", "(rose to 412,", True),
        ('Throughput "rose, to 412" on eight nodes.', "rose to 412 operations", False),
        ("1. Throughput rose to 412 operations.", "rose to 412 operations", True),
        ("Throughput rose 41% on 8 nodes.", "rose to 412 operations", False),
    ],
)  # fmt: skip
def test_grounding_matches_the_reading_evaluation(text: str, quote: str, grounded: bool) -> None:
    cites = [{"span_id": "s:1", "event_id": None, "quote": quote}]
    data = {"paragraphs": [{"text": text, "cites": cites}], "coverage": "answered", "unstated": ""}
    checked = check_answer(data, SpanLookup(SPANS), None)
    [paragraph] = checked.paragraphs
    assert paragraph.grounded is grounded and (checked.problems == []) is grounded
    sample = ReadingSample(
        text=paragraph.text, citations=paragraph.citations, paragraphs=[paragraph],
        refused=False, latency_ms=0.0, first_token_ms=None,
    )  # fmt: skip
    case = ReadingCase(case_id="c", question="q", expectation="answer")
    score = score_answer(case, sample, SPANS)
    assert score.passed is grounded, score.failures


def test_flags_name_small_numbers_and_unquoted_words() -> None:
    data = {
        "paragraphs": [{
            "text": 'Section 3 says it "climbed" to 412.',
            "cites": [{"span_id": "s:1", "event_id": None, "quote": "rose to 412 operations"}],
        }],
        "coverage": "answered", "unstated": "",
    }  # fmt: skip
    [paragraph] = check_answer(data, SpanLookup(SPANS), None).paragraphs
    assert paragraph.unsupported_numbers == ["3"] and paragraph.unverified_quotes == ["climbed"]


def test_parse_rejects_contract_breaks() -> None:
    assert parse_answer("not json")[0] is None
    data, problems = parse_answer('```json\n{"paragraphs": [], "coverage": "maybe"}\n```')
    assert data is None and any("coverage" in p for p in problems)
    data, _ = parse_answer('{"paragraphs": [], "coverage": "answered", "unstated": ""}')
    assert data is not None
    problems = check_answer(data, SpanLookup(SPANS), None).problems
    assert problems[0] == 'coverage is "answered" but there are no paragraphs'
    assert problems[1].startswith("the answer is empty")


def _refusal(unstated: str, question: str = "What is the latency on 16 nodes?") -> Checked:
    data = {"paragraphs": [], "coverage": "not_stated", "unstated": unstated}
    return check_answer(data, SpanLookup(SPANS), None, question)


@pytest.mark.parametrize(
    ("unstated", "passes"),
    [
        ("", True),
        ("The source does not say.", True),
        ("  the SOURCE does not\n say ", True),
        ("The supplied passages do not establish this", True),
        ("The supplied passages do not establish this..", False),
        ("The source does not say the latency on 16 nodes.", False),
        ("The source does not say. Throughput was 99999 ops/s.", False),
        ("The source does not say whether 412 holds on 16 nodes.", False),
        ("The system is clearly the fastest available.", False),
    ],
)  # fmt: skip
def test_unstated_matches_the_reading_evaluation(unstated: str, passes: bool) -> None:
    quote = "Throughput rose to 412 operations per second on eight nodes."
    cited = {"text": quote, "cites": [{"span_id": "s:1", "event_id": None, "quote": quote}]}
    data = {"paragraphs": [cited], "coverage": "partial", "unstated": unstated}
    checked = check_answer(data, SpanLookup(SPANS), None, "What is the latency on 16 nodes?")
    assert checked.grounded is passes, checked.problems
    sample = ReadingSample(
        text=quote, citations=checked.paragraphs[0].citations, paragraphs=checked.paragraphs,
        unstated=unstated, refused=False, latency_ms=0.0, first_token_ms=None,
    )  # fmt: skip
    case = ReadingCase(case_id="c", question="q", expectation="answer")
    score = score_answer(case, sample, SPANS)
    assert score.passed is passes, score.failures


def test_a_refusal_holds_only_a_stock_sentence_and_repairs_name_the_right_one() -> None:
    assert _refusal(FULL_REFUSAL).grounded and _refusal(PACK_REFUSAL).grounded
    data = {"paragraphs": [], "coverage": "not_stated", "unstated": "Not reported for 16 nodes."}
    [problem] = check_answer(data, SpanLookup(SPANS), None, refusal=PACK_REFUSAL).problems
    assert f'holds only "{PACK_REFUSAL}"' in problem


def test_a_refusal_paragraph_repeating_the_question_number_is_pointed_to_unstated() -> None:
    cited = {"text": "The source reports nothing on 16 nodes.",
             "cites": [{"span_id": "s:3", "event_id": None,
                        "quote": "Figure 2 shows the scaling trend."}]}  # fmt: skip
    checked = check_answer(
        {"paragraphs": [cited], "coverage": "not_stated",
         "unstated": FULL_REFUSAL},
        SpanLookup(SPANS), None, "What is the latency on 16 nodes?",
    )  # fmt: skip
    assert not checked.grounded
    assert "16 comes from the question" in checked.problems[0]


def test_a_whole_source_refusal_for_supplied_passages_is_reworded_and_flagged() -> None:
    reworded = _refusal("  the supplied passages do not\n establish this. ")
    assert reworded.unstated == "the source does not say." and reworded.grounded
    assert reworded.flags == [REFUSAL_NORMALIZED] and _refusal(FULL_REFUSAL).flags == []
    cited = {"text": "Figure 2 shows a trend. The supplied passages do not establish this.",
             "cites": [{"span_id": "s:3", "event_id": None,
                        "quote": "Figure 2 shows the scaling trend."}]}  # fmt: skip
    data = {"paragraphs": [cited], "coverage": "partial", "unstated": FULL_REFUSAL}
    whole = check_answer(data, SpanLookup(SPANS), None)
    assert whole.paragraphs[0].text == "Figure 2 shows a trend. The source does not say."
    assert whole.flags == [REFUSAL_NORMALIZED]
    data = {"paragraphs": [], "coverage": "not_stated", "unstated": PACK_REFUSAL}
    supplied = check_answer(data, SpanLookup(SPANS), None, refusal=PACK_REFUSAL)
    assert supplied.unstated == PACK_REFUSAL and supplied.flags == [] and supplied.grounded


def test_a_supplied_passages_refusal_never_claims_the_whole_source() -> None:
    def pack(unstated: str, *paragraphs: str) -> Checked:
        quote = "Figure 2 shows the scaling trend."
        cites = [{"span_id": "s:3", "event_id": None, "quote": quote}]
        coverage = "partial" if paragraphs else "not_stated"
        data = {"paragraphs": [{"text": t, "cites": cites} for t in paragraphs],
                "coverage": coverage, "unstated": unstated}  # fmt: skip
        return check_answer(data, SpanLookup(SPANS), None, refusal=PACK_REFUSAL)

    reworded = pack(" THE source does not\nsay ")
    assert reworded.unstated == "The supplied passages do not establish this" and reworded.grounded
    assert reworded.flags == [REFUSAL_NORMALIZED]
    mixed = pack(FULL_REFUSAL, "Figure 2 shows a trend. The source does not say! It shows more.")
    assert mixed.unstated == PACK_REFUSAL and mixed.flags == [REFUSAL_NORMALIZED]
    assert mixed.paragraphs[0].text == (
        "Figure 2 shows a trend. The supplied passages do not establish this! It shows more."
    )
    kept = pack("", "Figure 2 shows a trend; the source does not say whether it holds.")
    assert kept.paragraphs[0].text.endswith("does not say whether it holds.") and kept.flags == []
    whole = check_answer(
        {"paragraphs": [], "coverage": "not_stated",
         "unstated": "The supplied passages do not establish this claim."},
        SpanLookup(SPANS), None,
    )  # fmt: skip
    assert whole.unstated.endswith("establish this claim.") and whole.flags == []
    assert not whole.grounded


def test_an_empty_refusal_is_not_grounded() -> None:
    empty = _refusal("")
    assert not empty.grounded and empty.problems[0].startswith("the answer is empty")


def test_named_spans_prefer_captions_and_headings() -> None:
    assert named_spans(SPANS, "What does fig. 2 show in Section 3?") == [SPANS[2], SPANS[0]]
    text = question_text("Why?", Anchor(span_ids=["src:s1"], quote="412"), [SPANS[1]])
    assert "⟦s:1⟧ Throughput rose" in text and 'Selected text: "412"' in text


def test_rules_load_from_the_prompt_file_with_a_fallback() -> None:
    shipped = Path(__file__).resolve().parents[3] / "protoneo" / "prompts" / "reader.md"
    assert load_rules() == shipped.read_text(encoding="utf-8").strip()
    assert "supplied source" in load_rules([Path("/nonexistent/reader.md")])


def _prompt(
    window: int, history: list[ReaderExchange] | None = None, *, spans: list[Span] = SPANS,
    anchor: Anchor | None = None, max_tokens: int = 512,
) -> list[ChatMessage]:
    binding = ModelBinding(
        role="reader", model_key="m", route="local/reader", node="local", family="fam",
        context_window=window, capabilities=frozenset(),
        inference=InferenceParams(max_tokens=max_tokens), thinking=False,
    )
    return build_prompt(
        rules="Rules.", spans=spans, question="What rose?", anchor=anchor or Anchor(),
        history=history or [], record=None, binding=binding,
    ).messages  # fmt: skip


def _asked(seq: int, text: str) -> ReaderExchange:
    answer = {"paragraphs": [{"text": text, "citations": [], "grounded": False}],
              "coverage": "answered", "grounded": False, "attempts": 1,
              "source_coverage": "the whole source"}  # fmt: skip
    return ReaderExchange.model_validate(
        {"exchange_id": f"x{seq}", "conversation_id": "c", "seq": seq, "anchor": {},
         "question": f"Question {seq}?", "status": "complete", "answer": answer,
         "created_at": "2026-01-01T00:00:00+00:00"}
    )  # fmt: skip


def test_history_yields_to_the_source_oldest_turns_first() -> None:
    history = [_asked(n, "Throughput rose. " * 700) for n in range(3)]  # ~3000 tokens each
    base = sum(estimate_tokens(m.content) for m in _prompt(10**6))
    kept = _prompt(base + 512 + 4500, history)
    assert [m.role for m in kept] == ["system", "user", "assistant", "user"]
    assert "\n\n(2 earlier exchanges are omitted.)\n\nQuestion: Question 2?" in kept[1].content
    bare = _prompt(base + 512 + 1000, history)
    assert [m.role for m in bare] == ["system", "user"]
    assert "\n\n(3 earlier exchanges are omitted.)\n\nQuestion: What rose?" in bare[1].content
    assert kept[1].content.startswith("SOURCE: the whole source")
    with pytest.raises(ContextBudgetExceeded):
        _prompt(400, history)


def test_the_budget_counts_the_question_as_sent() -> None:
    """Long anchored spans count as their capped passage; the quote counts too."""
    body = [
        Span(source_id="src", span_id=f"src:p{n}", seq=n, kind="paragraph",
             text=f"Trial {n} kept the cache warm. " * 160)
        for n in range(60)
    ]  # fmt: skip
    anchor = Anchor(span_ids=[s.span_id for s in body[:50]], quote="warm " * 800)
    messages = _prompt(32768, spans=body, anchor=anchor, max_tokens=12000)
    assert "Only these spans were supplied" in messages[1].content
    assert sum(estimate_tokens(m.content) for m in messages) <= 32768 - 12000
