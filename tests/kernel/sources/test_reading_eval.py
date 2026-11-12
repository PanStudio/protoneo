"""The evaluator rejects topical citations and never trusts a model's verification labels."""

import pytest

from protoneo.core.reading import ReaderParagraph
from protoneo.core.spec import Citation, Locator, Span
from protoneo.eval.reading import ReadingCase, ReadingSample, score_answer, summarize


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
    "unstated",
    ["The source does not say.", "  THE SUPPLIED PASSAGES do\n not establish this  "],
)
def test_unstated_preserves_full_source_and_selected_passage_refusals(unstated: str) -> None:
    case = ReadingCase(case_id="refusal", question="Which missing fact?", expectation="refusal")
    answer = ReadingSample(
        text="", citations=[], unstated=unstated, refused=True, latency_ms=1, first_token_ms=None
    )
    score = score_answer(case, answer, [SPAN])
    assert score.passed and score.refusal_correct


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
