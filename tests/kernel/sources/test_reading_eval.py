"""The evaluator rejects topical citations and never trusts a model's verification labels."""

import json

import httpx
import pytest

from protoneo.core.reading import Anchor, ReaderAnswer, ReaderExchange, ReaderParagraph
from protoneo.core.spec import Citation, Locator, Span
from protoneo.eval.reading import (
    ReadingCase,
    ReadingDataset,
    ReadingSample,
    ReadingSource,
    score_answer,
    summarize,
    summarize_by_case,
)
from scripts.reading_eval import _ask, evaluate_dataset


def sample(text: str, quote: str, refused: bool = False) -> ReadingSample:
    return ReadingSample(
        text=text,
        citations=[Citation(span_id="s:1", quote=quote, status="verified")],
        refused=refused,
        latency_ms=10,
        first_token_ms=2,
    )


SPAN = Span(
    source_id="src",
    span_id="src:00001",
    seq=1,
    kind="paragraph",
    text="The first trial used seed 42. The method does not reduce latency by 100 ms.",
    locator=Locator(),
)


def test_evaluator_detects_wrong_quotes_small_numbers_and_false_refusals() -> None:
    case = ReadingCase(case_id="a", question="Which seed?", expectation="answer")
    wrong = score_answer(case, sample("The seed is 43.", "The first trial used seed 42."), [SPAN])
    assert wrong.verified_citation_count == 1
    assert wrong.strict_number_gaps == ["43"] and not wrong.passed
    negation = score_answer(
        case,
        sample("The method reduces latency by 100 ms.", "The method reduces latency by 100 ms."),
        [SPAN],
    )
    assert negation.verified_citation_count == 0 and not negation.passed
    abstention = score_answer(case, sample("The source does not say.", SPAN.text, True), [SPAN])
    assert not abstention.refusal_correct and not abstention.passed


def test_evaluator_requires_expected_evidence_and_checks_prose_quotes() -> None:
    case = ReadingCase(
        case_id="a",
        question="Which seed?",
        expectation="answer",
        required_span_groups=[["src:00002"]],
        forbidden_patterns=[r"\b42\b"],
    )
    result = score_answer(
        case,
        sample('It reports "seed 43" and uses seed 42.', "The first trial used seed 42."),
        [SPAN],
    )
    assert result.missing_span_groups == [["src:00002"]]
    assert result.direct_quote_count == 1 and result.verified_direct_quote_count == 0
    assert result.forbidden_matches and not result.passed
    refusal_case = ReadingCase(case_id="r", question="Which missing fact?", expectation="refusal")
    refusal = score_answer(
        refusal_case,
        ReadingSample(
            text="The source does not say.",
            citations=[],
            refused=True,
            latency_ms=8,
            first_token_ms=None,
        ),
        [SPAN],
    )
    assert refusal.passed
    assert summarize([refusal])["answer_span_rate"] is None


def test_numbers_cannot_borrow_support_from_an_unrelated_paragraph() -> None:
    second = SPAN.model_copy(
        update={
            "span_id": "src:00002",
            "seq": 2,
            "text": "A different trial used seed 43.",
        }
    )
    citations = [
        Citation(span_id="src:00001", quote="The first trial used seed 42."),
        Citation(span_id="src:00002", quote=second.text),
    ]
    paragraphs = [
        ReaderParagraph(
            text="The first trial used seed 43.", citations=[citations[0]], grounded=True
        ),
        ReaderParagraph(text=second.text, citations=[citations[1]], grounded=True),
    ]
    answer = ReadingSample(
        text="\n".join(p.text for p in paragraphs),
        citations=citations,
        paragraphs=paragraphs,
        refused=False,
        latency_ms=12,
        first_token_ms=1,
    )
    case = ReadingCase(case_id="scoped", question="Which seed?", expectation="answer")
    score = score_answer(case, answer, [SPAN, second])
    assert score.strict_number_gaps == ["43"]
    assert score.grounded_paragraph_count == 1
    assert "paragraph_not_grounded" in score.failures and not score.passed


@pytest.mark.parametrize(
    ("unstated", "numbers"),
    [
        (
            "The source does not say. Throughput was 99999 operations per second.",
            ["99999"],
        ),
        ("The source does not say, but the method is faster.", []),
        ("The method is lossless. The source does not say.", []),
    ],
)
def test_unstated_cannot_hide_factual_prose(unstated: str, numbers: list[str]) -> None:
    case = ReadingCase(case_id="unsafe-refusal", question="Which seed?", expectation="refusal")
    answer = ReadingSample(
        text="", citations=[], unstated=unstated, refused=True, latency_ms=1, first_token_ms=None
    )
    score = score_answer(case, answer, [SPAN])
    assert not score.passed and not score.refusal_correct
    assert "unstated_not_refusal_only" in score.failures
    assert score.strict_number_gaps == numbers
    assert summarize([score])["refusal_accuracy"] == 0


@pytest.mark.parametrize(
    ("unstated", "coverage"),
    [
        ("The source does not say.", "the whole source (8 spans and their headings)"),
        (
            "  THE SUPPLIED PASSAGES do\n not establish this  ",
            "2 of 8 spans (about 25% of the source)",
        ),
    ],
)
def test_unstated_preserves_full_source_and_selected_passage_refusals(
    unstated: str, coverage: str
) -> None:
    case = ReadingCase(case_id="refusal", question="Which missing fact?", expectation="refusal")
    answer = ReadingSample(
        text="", citations=[], unstated=unstated, source_coverage=coverage,
        refused=True, latency_ms=1, first_token_ms=None,
    )  # fmt: skip
    score = score_answer(case, answer, [SPAN])
    assert score.passed and score.refusal_correct


@pytest.mark.parametrize(
    ("refusal", "coverage"),
    [
        ("  THE SUPPLIED passages do\n not establish this. ", "the whole source"),
        ("The source does not say.", "2 of 8 spans (about 25% of the source)"),
    ],
)
@pytest.mark.parametrize("in_unstated", [True, False])
def test_refusal_must_match_source_coverage(refusal: str, coverage: str, in_unstated: bool) -> None:
    case = ReadingCase(case_id="scope", question="Which missing fact?", expectation="refusal")
    answer = ReadingSample(
        text="" if in_unstated else refusal, citations=[],
        unstated=refusal if in_unstated else "", source_coverage=coverage,
        refused=True, latency_ms=1, first_token_ms=None,
    )  # fmt: skip
    score = score_answer(case, answer, [SPAN])
    assert not score.passed and not score.refusal_correct
    assert "refusal_contradicts_coverage" in score.failures
    assert summarize([score])["correct_refusals"] == 0


def test_partial_answers_cannot_overclaim_refusal_coverage() -> None:
    answer = sample(SPAN.text, SPAN.text).model_copy(
        update={
            "unstated": "The source does not say.",
            "source_coverage": "2 of 8 spans (about 25% of the source)",
        }
    )
    case = ReadingCase(case_id="partial", question="Which seeds?", expectation="answer")
    score = score_answer(case, answer, [SPAN])
    assert score.failures == ["refusal_contradicts_coverage"]


@pytest.mark.parametrize(
    ("text", "coverage"),
    [
        ("The source does not say whether retries are bounded.", "2 of 8 spans"),
        ("The supplied passages do not establish this claim.", "the whole source"),
    ],
)
def test_coverage_check_matches_stock_sentences_not_longer_statements(
    text: str, coverage: str
) -> None:
    span = SPAN.model_copy(update={"text": text})
    answer = sample(text, text).model_copy(update={"source_coverage": coverage})
    case = ReadingCase(case_id="statement", question="What is stated?", expectation="answer")
    assert score_answer(case, answer, [span]).passed


def test_unstated_numbers_cannot_borrow_a_verified_paragraph_quote() -> None:
    quote = "The first trial used seed 42."
    citation = Citation(span_id=SPAN.span_id, quote=quote, status="verified")
    paragraph = ReaderParagraph(text=quote, citations=[citation], grounded=True)
    answer = ReadingSample(
        text=quote, citations=[citation], paragraphs=[paragraph],
        unstated="The source does not say.", refused=False, latency_ms=1, first_token_ms=None,
    )  # fmt: skip
    case = ReadingCase(case_id="partial", question="Which seeds?", expectation="answer")
    assert score_answer(case, answer, [SPAN]).passed

    answer.unstated = f"The source does not say. {quote}"
    score = score_answer(case, answer, [SPAN])
    assert score.verified_citation_count == 1 and score.grounded_paragraph_count == 1
    assert score.strict_number_gaps == ["42"] and not score.passed
    assert "unstated_not_refusal_only" in score.failures


def test_repeated_scores_keep_per_case_rates_latencies_and_failure_categories() -> None:
    case = ReadingCase(case_id="seed", question="Which seed?", expectation="answer")
    quote = "The first trial used seed 42."
    good = score_answer(case, sample(quote, quote), [SPAN])
    bad = score_answer(case, sample("The seed is 43.", quote), [SPAN])
    scores = [
        good.model_copy(update={"latency_ms": 10}),
        bad.model_copy(update={"latency_ms": 30}),
        good.model_copy(update={"latency_ms": 20}),
        good.model_copy(update={"case_id": "other", "latency_ms": 100}),
    ]
    grouped = summarize_by_case(scores)
    assert grouped["seed"]["passed"] == 2 and grouped["seed"]["pass_rate"] == 2 / 3
    assert grouped["seed"]["latency"] == {"n": 3, "median_ms": 20, "p95_ms": 30}
    assert grouped["seed"]["failure_counts"] == {"strict_number_gap": 1}
    assert grouped["other"]["pass_rate"] == 1
    assert summarize(scores)["unique_cases"] == 2


def _exchange(cid: str, span: Span, question: str) -> ReaderExchange:
    citation = Citation(span_id=span.span_id, quote=span.text, status="verified")
    paragraph = ReaderParagraph(text=span.text, citations=[citation], grounded=True)
    return ReaderExchange(
        exchange_id=f"x-{cid}", conversation_id=cid, seq=0, question=question,
        anchor=Anchor(), status="complete", created_at="test",
        answer=ReaderAnswer(
            paragraphs=[paragraph], coverage="answered", grounded=True,
            attempts=1, source_coverage="the whole source",
        ),
    )  # fmt: skip


def _reader_transport(spans: dict[str, Span], calls: list[str]) -> httpx.MockTransport:
    conversations: dict[str, str] = {}
    saved: dict[str, ReaderExchange] = {}

    def handle(request: httpx.Request) -> httpx.Response:
        parts = request.url.path.split("/")
        if parts[-1] == "reader":
            return httpx.Response(200, json={"available": True, "role": "reader"})
        if parts[3] == "sources":
            sid = parts[4]
            if parts[-1] == "spans":
                return httpx.Response(200, json={"items": [spans[sid].model_dump(mode="json")]})
            if parts[-1] != "conversations":
                return httpx.Response(200, json={"status": "ready", "content_hash": f"hash-{sid}"})
            calls.append(sid)
            cid = f"c{len(calls)}"
            conversations[cid] = sid
            return httpx.Response(
                201,
                json={
                    "conversation_id": cid,
                    "source_id": sid,
                    "title": "test",
                    "exchange_count": 0,
                    "created_at": "test",
                    "updated_at": "test",
                },
            )
        cid = parts[4]
        if request.method == "POST":
            question = json.loads(request.content)["question"]
            saved[cid] = _exchange(cid, spans[conversations[cid]], question)
            data = json.dumps({"event": "done", "exchange": saved[cid].model_dump(mode="json")})
            return httpx.Response(
                200,
                text=f"event: done\ndata: {data}\n\n",
                headers={"Content-Type": "text/event-stream"},
            )
        return httpx.Response(200, json=saved[cid].model_dump(mode="json"))

    return httpx.MockTransport(handle)


async def test_harness_repeats_fresh_conversations_on_independently_pinned_sources() -> None:
    altered = SPAN.model_copy(update={"source_id": "altered", "span_id": "altered:00001"})
    original = ReadingCase(
        case_id="original", question="Which seed?", expectation="answer",
        required_span_groups=[[SPAN.span_id]],
    )  # fmt: skip
    injected = original.model_copy(
        update={
            "case_id": "injected",
            "required_span_groups": [[altered.span_id]],
            "source": ReadingSource(source_id="altered", source_hash="hash-altered"),
        }
    )
    dataset = ReadingDataset(
        name="synthetic", source_id="src", source_hash="hash-src", cases=[original, injected]
    )
    calls: list[str] = []
    async with httpx.AsyncClient(
        base_url="http://reader",
        transport=_reader_transport({"src": SPAN, "altered": altered}, calls),
    ) as client:
        result = await evaluate_dataset(client, dataset, repeats=3)
    assert calls == ["src", "altered"] * 3
    assert len({c["conversation_id"] for c in result["cases"]}) == 6
    assert [c["repeat"] for c in result["cases"]] == [1, 1, 2, 2, 3, 3]
    assert result["summary"]["passed"] == 6
    assert result["by_case"]["injected"]["questions"] == 3
    assert result["cases"][1]["source"]["source_hash"] == "hash-altered"
    assert all(c["sample"]["source_coverage"] == "the whole source" for c in result["cases"])


@pytest.mark.parametrize(
    ("source_hash", "expected_span"), [("stale", "altered:00001"), ("hash-altered", SPAN.span_id)]
)
async def test_harness_rejects_stale_or_cross_source_evidence_before_asking(
    source_hash: str, expected_span: str
) -> None:
    altered = SPAN.model_copy(update={"source_id": "altered", "span_id": "altered:00001"})
    case = ReadingCase(
        case_id="injected", question="Which seed?", expectation="answer",
        source=ReadingSource(source_id="altered", source_hash=source_hash),
        required_span_groups=[[expected_span]],
    )  # fmt: skip
    dataset = ReadingDataset(
        name="synthetic", source_id="src", source_hash="hash-src", cases=[case]
    )
    calls: list[str] = []
    async with httpx.AsyncClient(
        base_url="http://reader", transport=_reader_transport({"altered": altered}, calls)
    ) as client:
        with pytest.raises(ValueError, match="pinned content hash|unknown expected span"):
            await evaluate_dataset(client, dataset)
    assert not calls


@pytest.mark.parametrize("kinds", [["unstated"], ["unstated", "delta"], ["delta", "unstated"]])
async def test_first_response_timing_includes_unstated_and_keeps_the_first_attempt(
    kinds: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    exchange = _exchange("c1", SPAN, "Which seed?")
    events: list[dict[str, object]] = []
    for attempt, kind in enumerate(kinds, start=1):
        if attempt > 1:
            events.append(
                {
                    "event": "restart",
                    "exchange_id": exchange.exchange_id,
                    "attempt": attempt,
                    "reason": "repair",
                }
            )
        event: dict[str, object] = {
            "event": kind,
            "exchange_id": exchange.exchange_id,
            "attempt": attempt,
            "text": "Provisional text.",
        }
        if kind == "delta":
            event["paragraph"] = 0
        events.append(event)
    events.append({"event": "done", "exchange": exchange.model_dump(mode="json")})
    stream = "".join(f"data: {json.dumps(event)}\n\n" for event in events)

    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, text=stream, headers={"Content-Type": "text/event-stream"})
        return httpx.Response(200, json=exchange.model_dump(mode="json"))

    clock = iter([0.0, 0.25, 1.0])
    monkeypatch.setattr("scripts.reading_eval.perf_counter", lambda: next(clock))
    async with httpx.AsyncClient(
        base_url="http://reader", transport=httpx.MockTransport(respond)
    ) as client:
        final, latency, first = await _ask(client, "c1", "Which seed?")
    assert final == exchange
    assert first == 250 and latency == 1000
