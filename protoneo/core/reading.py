"""The reading room vocabulary: notes on a source and grounded conversations (D-40).

A note is human text anchored to span ids and, optionally, to an exact
selection inside them. Notes never reach a model.

A conversation asks one source questions. Each exchange holds the question,
the passage it was asked about, and the reader's answer. Every answer
paragraph carries citations that the kernel checked mechanically: a quote is
``verified`` only when it occurs in the cited span or its neighbors, and a
number the paragraph states but no verified quote or cited span contains is
listed in ``unsupported_numbers``. When a conversation is bound to a run, the
reader may also cite events of that run's record.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel

from protoneo.core.spec import Citation

__all__ = [
    "READER_ROLE",
    "Anchor",
    "AnswerCoverage",
    "Conversation",
    "ConversationDetail",
    "ExchangeStatus",
    "Note",
    "QuoteStatus",
    "ReaderAnswer",
    "ReaderDelta",
    "ReaderDone",
    "ReaderError",
    "ReaderEvent",
    "ReaderExchange",
    "ReaderInfo",
    "ReaderParagraph",
    "ReaderPhase",
    "ReaderRestart",
    "ReaderStarted",
    "ReaderStatus",
    "ReaderStreamEvent",
    "ReaderUnstated",
]

READER_ROLE = "reader"
"""The lineup role that answers questions about a source."""

QuoteStatus = Literal["verified", "unverified"]
AnswerCoverage = Literal["answered", "partial", "not_stated"]
ExchangeStatus = Literal["answering", "complete", "failed", "interrupted"]
ReaderPhase = Literal["reading", "thinking", "writing", "verifying"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Anchor(_Model):
    """Where a note or a question points: spans and an optional exact selection.

    No span ids means the whole source. ``quote`` is the selected text; the
    kernel sets ``quote_status`` by matching it against the anchored spans and
    their neighbors.
    """

    span_ids: list[str] = []
    quote: str | None = None
    quote_status: QuoteStatus | None = None


class Note(_Model):
    note_id: str
    source_id: str
    anchor: Anchor
    body: str
    created_at: str
    updated_at: str


class ReaderParagraph(_Model):
    """One answer paragraph, its citations, and the kernel's verdict on them.

    ``grounded`` is true when the paragraph cites at least once, every citation
    is verified, and ``unsupported_numbers`` and ``unverified_quotes`` are empty.
    ``unsupported_numbers`` lists every number in the text, small integers and
    years included, that none of the paragraph's own verified quotes contains.
    ``unverified_quotes`` lists words the text puts in quotation marks that none
    of the paragraph's verified citations contains.
    """

    text: str
    citations: list[Citation]
    unsupported_numbers: list[str] = []
    unverified_quotes: list[str] = []
    grounded: bool


class ReaderAnswer(_Model):
    """The reader's final answer after verification.

    ``coverage`` is the reader's own claim: the source answers the question,
    answers part of it, or does not say. ``unstated`` is empty or one stock
    refusal: "The source does not say." when the reader saw the whole source,
    "The supplied passages do not establish this." when it saw only some spans;
    any other text there is a problem. ``problems`` lists what the checks still
    found wrong in the kept attempt after the last repair, such as an ungrounded
    paragraph, a claim in ``unstated``, an empty answer or a reply cut off at the
    token limit.
    ``flags`` names the kernel's deterministic rewrites of the model's answer,
    made before the checks: ``refusal_normalized`` when a stock refusal did not
    match ``source_coverage`` and was reworded, in ``unstated`` and in every
    paragraph: to "The source does not say" when the reader saw the whole source,
    to "The supplied passages do not establish this" when it saw only some spans.
    ``grounded`` holds when ``problems`` is empty and every paragraph is grounded.
    ``attempts`` counts model calls; a second attempt means the first failed
    verification and was repaired. ``source_coverage`` states how much of the
    source the reader saw, and ``record_coverage`` how much of the bound run's
    record, so nothing is cut silently.
    """

    paragraphs: list[ReaderParagraph]
    coverage: AnswerCoverage
    unstated: str = ""
    grounded: bool
    problems: list[str] = []
    flags: list[str] = []
    attempts: int = Field(ge=1)
    source_coverage: str
    record_coverage: str | None = None


class ReaderExchange(_Model):
    """One question and its answer within a conversation.

    ``answer`` is null while ``status`` is ``answering`` and when the exchange
    failed; ``error`` then says why.
    """

    exchange_id: str
    conversation_id: str
    seq: int = Field(ge=0)
    question: str
    anchor: Anchor
    status: ExchangeStatus
    answer: ReaderAnswer | None = None
    error: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    created_at: str
    completed_at: str | None = None


class Conversation(_Model):
    """A conversation with one source, optionally bound to a run's record."""

    conversation_id: str
    source_id: str
    run_id: str | None = None
    title: str
    exchange_count: int = Field(ge=0)
    created_at: str
    updated_at: str


class ConversationDetail(Conversation):
    exchanges: list[ReaderExchange]


class ReaderInfo(_Model):
    """Whether the lineup binds the ``reader`` role, and to what."""

    available: bool
    role: str
    model: str | None = None
    context_window: int | None = None
    detail: str | None = None


# Stream events. Each ``data:`` line of the answer stream is one of these,
# discriminated by ``event``.


class ReaderStarted(_Model):
    """The question is stored; the exchange is ``answering``."""

    event: Literal["started"] = "started"
    exchange: ReaderExchange


class ReaderStatus(_Model):
    """Progress before text arrives, or while verifying it."""

    event: Literal["status"] = "status"
    exchange_id: str
    phase: ReaderPhase
    detail: str = ""


class ReaderDelta(_Model):
    """Text appended to paragraph ``paragraph`` of attempt ``attempt``."""

    event: Literal["delta"] = "delta"
    exchange_id: str
    attempt: int = Field(ge=1)
    paragraph: int = Field(ge=0)
    text: str


class ReaderRestart(_Model):
    """Attempt ``attempt`` starts over; drop every delta of earlier attempts."""

    event: Literal["restart"] = "restart"
    exchange_id: str
    attempt: int = Field(ge=2)
    reason: str


class ReaderUnstated(_Model):
    """The answer's ``unstated`` sentence for attempt ``attempt``, sent once whole.

    A refusal has no paragraphs, so this is how its sentence shows before
    ``done``. It is provisional like ``delta``: a ``restart`` drops it, and
    ``done`` carries the checked answer, whose ``unstated`` may differ.
    """

    event: Literal["unstated"] = "unstated"
    exchange_id: str
    attempt: int = Field(ge=1)
    text: str = Field(min_length=1)


class ReaderDone(_Model):
    """The verified, stored exchange. The last event of a successful stream."""

    event: Literal["done"] = "done"
    exchange: ReaderExchange


class ReaderError(_Model):
    """The exchange failed and is stored as ``failed``. The last event of the stream."""

    event: Literal["error"] = "error"
    exchange_id: str | None = None
    detail: str


ReaderEvent = (
    ReaderStarted
    | ReaderStatus
    | ReaderDelta
    | ReaderUnstated
    | ReaderRestart
    | ReaderDone
    | ReaderError
)


class ReaderStreamEvent(RootModel[Annotated[ReaderEvent, Field(discriminator="event")]]):
    """One event of the answer stream; ``event`` names its kind."""
