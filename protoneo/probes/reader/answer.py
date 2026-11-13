"""One reader answer: stream the model's JSON, verify it, repair it once.

Paragraph text streams as ``delta`` events while the model writes. The full
answer is then parsed and checked mechanically. When the checks find
problems, a second attempt sends the same prompt with the problems appended
to the question, never the rejected answer, and a ``restart`` event tells the
client to drop the first attempt's text. The attempt with fewer problems is
kept (the later one on a tie); an answer that never parses fails the exchange.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from protoneo.core.errors import ProtoNeoError
from protoneo.core.reading import (
    ReaderAnswer,
    ReaderDelta,
    ReaderEvent,
    ReaderRestart,
    ReaderStatus,
    ReaderUnstated,
)
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.lineup import ModelBinding
from protoneo.llm.model_identity import served_model_matches
from protoneo.llm.types import ChatMessage, JsonSchemaFormat, LLMRequest, LLMResult
from protoneo.probes.reader.check import (
    ANSWER_SCHEMA,
    Checked,
    check_answer,
    normalize_refusal,
    parse_answer,
)
from protoneo.probes.reader.prompt import Prompt
from protoneo.probes.reader.stream import ParagraphStream
from protoneo.sources.verify import SpanLookup

__all__ = ["ATTEMPTS", "Outcome", "ReaderFailed", "answer_question"]

ATTEMPTS = 2
SEED = 0
_MAX_PROBLEMS = 12
_CUT_OFF = "the answer was cut off at the token limit; answer more briefly"

Emit = Callable[[ReaderEvent], None]


class ReaderFailed(ProtoNeoError):
    """The reader could not produce an answer; the message says why."""

    title = "Reader failed"
    status = 502


@dataclass(frozen=True)
class Outcome:
    answer: ReaderAnswer
    model: str
    prompt_tokens: int
    completion_tokens: int


@dataclass
class _Usage:
    prompt: int = 0
    completion: int = 0

    def add(self, result: LLMResult) -> None:
        self.prompt += result.usage.prompt_tokens
        self.completion += result.usage.completion_tokens


async def answer_question(
    *,
    llm: LLMGateway,
    binding: ModelBinding,
    prompt: Prompt,
    lookup: SpanLookup,
    exchange_id: str,
    tags: dict[str, str],
    emit: Emit,
) -> Outcome:
    """The verified answer, after at most ``ATTEMPTS`` model calls."""
    fmt = None
    if llm.capabilities(binding.route).json_schema:
        fmt = JsonSchemaFormat(name="reader", json_schema=ANSWER_SCHEMA)
    usage = _Usage()
    best: tuple[Checked, list[str]] | None = None
    problems: list[str] = []
    attempt = 0
    for attempt in range(1, ATTEMPTS + 1):
        if attempt > 1:
            emit(ReaderRestart(exchange_id=exchange_id, attempt=attempt, reason=_reason(problems)))
        req = LLMRequest(
            model=binding.route, response_format=fmt, inference=binding.inference, seed=SEED,
            messages=_repair(prompt.messages, problems) if attempt > 1 else prompt.messages,
            tags={**tags, "attempt": str(attempt)},
        )  # fmt: skip
        emit(ReaderStatus(exchange_id=exchange_id, phase="thinking", detail=binding.route))
        result = await _call(llm, req, exchange_id, attempt, emit, prompt.refusal)
        usage.add(result)
        emit(ReaderStatus(exchange_id=exchange_id, phase="verifying"))
        checked, problems = _check(result, lookup, prompt)
        if checked is not None and (best is None or len(problems) <= len(best[1])):
            best = (checked, problems)
        if not problems:
            break
    if best is None:
        raise ReaderFailed(
            f"the answer did not follow the answer format after {attempt} attempts: "
            + "; ".join(problems[:3])
        )
    answer = _final(*best, attempt, prompt)
    return Outcome(answer, binding.route, usage.prompt, usage.completion)


def _check(
    result: LLMResult, lookup: SpanLookup, prompt: Prompt
) -> tuple[Checked | None, list[str]]:
    cut = [_CUT_OFF] if result.finish_reason == "length" else []
    data, problems = parse_answer(result.content)
    if data is None:
        return None, [*cut, *problems]
    checked = check_answer(data, lookup, prompt.events, prompt.question, prompt.refusal)
    return checked, [*cut, *checked.problems]


def _final(checked: Checked, problems: list[str], attempts: int, prompt: Prompt) -> ReaderAnswer:
    """The kept attempt; problems no repair resolved stay on it and keep it ungrounded."""
    return ReaderAnswer.model_validate(
        {
            "paragraphs": checked.paragraphs, "coverage": checked.coverage,
            "unstated": checked.unstated, "grounded": checked.grounded and not problems,
            "problems": problems, "flags": checked.flags, "attempts": attempts,
            "source_coverage": prompt.source_coverage, "record_coverage": prompt.record_coverage,
        }
    )  # fmt: skip


async def _call(
    llm: LLMGateway, req: LLMRequest, exchange_id: str, attempt: int, emit: Emit, refusal: str
) -> LLMResult:
    stream = ParagraphStream()
    writing = False

    def write(event: ReaderDelta | ReaderUnstated) -> None:
        nonlocal writing
        if not writing:
            emit(ReaderStatus(exchange_id=exchange_id, phase="writing"))
            writing = True
        emit(event)

    def on_token(chunk: str) -> None:
        for paragraph, text in stream.feed(chunk):
            write(
                ReaderDelta(
                    exchange_id=exchange_id, attempt=attempt, paragraph=paragraph, text=text
                )
            )
        unstated = normalize_refusal(stream.take_unstated() or "", refusal).strip()
        if unstated:
            write(ReaderUnstated(exchange_id=exchange_id, attempt=attempt, text=unstated))

    result = await llm.generate(req, on_token=on_token)
    if not served_model_matches(req.model, result.model_served):
        raise ReaderFailed(
            f"the gateway served {result.model_served!r} instead of the requested {req.model!r}"
        )
    return result


def _repair(messages: Sequence[ChatMessage], problems: Sequence[str]) -> list[ChatMessage]:
    """The prompt with the checks' findings appended to the question."""
    listed = "\n".join(f"- {p}" for p in problems[:_MAX_PROBLEMS])
    more = len(problems) - _MAX_PROBLEMS
    if more > 0:
        listed += f"\n- and {more} more of the same kinds"
    note = (
        "An earlier answer to this question was rejected by the service's checks:\n"
        f"{listed}\nAnswer again from the evidence, following the rules and the answer format."
    )
    last = messages[-1]
    return [*messages[:-1], last.model_copy(update={"content": f"{last.content}\n\n{note}"})]


def _reason(problems: Sequence[str]) -> str:
    head = "; ".join(problems[:2])
    more = f" (and {len(problems) - 2} more)" if len(problems) > 2 else ""
    return f"the checks found problems: {head}{more}"
