"""Reading room routes: notes on a source and grounded conversations (D-40).

Notes are private human text anchored to spans; no model ever reads them.
``POST /sources/{id}/notes/{note_id}/send`` is the one way a note reaches a run:
the human sends it, and it becomes their own event there.
A conversation asks one source questions, optionally against a run's record.
``POST /conversations/{conversation_id}/exchanges`` answers with a
``text/event-stream`` whose ``data:`` lines are ``ReaderStreamEvent`` objects,
discriminated by ``event``: ``started``, then ``status``, ``delta`` and
``unstated`` (the refusal or gap sentence, whole), with ``restart`` when a
repair attempt begins, then ``done`` or ``error``.
"""

# Annotations stay eager here: the stream route depends on a closure, which a
# postponed annotation could not resolve.

import re
from collections.abc import AsyncIterable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

from protoneo.api.v1.schemas import InterventionRequest, Page, SourceId
from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.reading import (
    READER_ROLE,
    Conversation,
    ConversationDetail,
    Note,
    ReaderExchange,
    ReaderInfo,
    ReaderStreamEvent,
)
from protoneo.ledger.types import LedgerEvent
from protoneo.probes.reader import Session
from protoneo.runtime.context import KernelContext

__all__ = [
    "AskRequest",
    "ConversationCreate",
    "NoteCreate",
    "NoteSend",
    "NoteUpdate",
    "reading_router",
]

ConversationId = Annotated[str, Path(description="Conversation id")]
NoteId = Annotated[str, Path(description="Note id")]


class _Body(BaseModel):
    """Unknown fields are a 422: a misplaced anchor must not become a whole-source note."""

    model_config = ConfigDict(extra="forbid")


class NoteCreate(_Body):
    """A note on the spans ``span_ids`` (none: the whole source) and an optional exact selection."""

    span_ids: list[str] = Field(default=[], max_length=200)
    quote: str | None = Field(default=None, max_length=4000)
    body: str = Field(min_length=1, max_length=20000)


class NoteUpdate(_Body):
    body: str = Field(min_length=1, max_length=20000)


class NoteSend(_Body):
    """Send the note into run ``run_id`` as its human participant's ``question`` or ``note``.

    ``addressed_to`` names the participants a question is for; it then stays open
    for them until answered.
    """

    run_id: str = Field(min_length=1)
    kind: Literal["question", "note"] = "question"
    addressed_to: list[str] = Field(default=[], max_length=50)


class ConversationCreate(_Body):
    """``run_id`` binds the conversation to that run's record, which the reader may cite."""

    run_id: str | None = None
    title: str | None = Field(default=None, max_length=200)


class AskRequest(_Body):
    """A question, optionally about the spans ``span_ids`` and the exact selection ``quote``."""

    question: str = Field(min_length=1, max_length=4000)
    span_ids: list[str] = Field(default=[], max_length=50)
    quote: str | None = Field(default=None, max_length=4000)


_CURSOR = re.compile(r"[0-9]{1,9}")


def _offset(cursor: str | None) -> int:
    """List cursors are offsets; a malformed one is a 422, not a silent restart."""
    if cursor is None:
        return 0
    if _CURSOR.fullmatch(cursor) is None:
        raise ValidationFailed(f"cursor {cursor!r} is not one this listing returned")
    return int(cursor)


def reading_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["reading"])

    @router.get("/reader")
    async def reader_info() -> ReaderInfo:
        if ctx.lineup is None:
            return ReaderInfo(available=False, role=READER_ROLE, detail="no lineup is loaded")
        try:
            binding = ctx.lineup.resolve(READER_ROLE)
        except NotFound as exc:
            return ReaderInfo(available=False, role=READER_ROLE, detail=str(exc))
        return ReaderInfo(
            available=True,
            role=READER_ROLE,
            model=binding.route,
            context_window=binding.context_window,
        )

    @router.get("/sources/{id}/notes")
    async def list_notes(
        source_id: SourceId,
        limit: int = Query(500, ge=1, le=1000),
        cursor: str | None = None,
    ) -> Page[Note]:
        """Notes in the order they were written. ``next_cursor`` continues the listing."""
        offset = _offset(cursor)
        items, more = await ctx.notes.list(source_id, limit, offset)
        return Page(items=items, next_cursor=str(offset + len(items)) if more else None)

    @router.post("/sources/{id}/notes", status_code=201)
    async def create_note(source_id: SourceId, body: NoteCreate) -> Note:
        """422 when a span id is not in this source; ``anchor.quote_status`` reports the match."""
        return await ctx.notes.create(source_id, body.span_ids, body.quote, body.body)

    @router.patch("/sources/{id}/notes/{note_id}")
    async def update_note(source_id: SourceId, note_id: NoteId, body: NoteUpdate) -> Note:
        return await ctx.notes.update(source_id, note_id, body.body)

    @router.post("/sources/{id}/notes/{note_id}/send", status_code=201)
    async def send_note(source_id: SourceId, note_id: NoteId, body: NoteSend) -> LedgerEvent:
        """Only when the human asks: the note's body becomes an event of the run's human
        participant, citing the note's anchor, with ``ext.note_id`` naming the note. The
        note itself stays private and unchanged; each send appends a new event. 404 for
        an unknown note, 422 when the run did not read this source or ``addressed_to``
        names no participant, 409 when the run has ended or has no human participant
        who may intervene."""
        note, citations = await ctx.notes.outgoing(source_id, note_id, body.run_id)
        sent = InterventionRequest(
            text=note.body, kind=body.kind, addressed_to=body.addressed_to, citations=citations
        )
        ext = {"note_id": note.note_id, "source_id": source_id}
        return await ctx.runs.intervene(body.run_id, sent, ext=ext)

    @router.delete("/sources/{id}/notes/{note_id}", status_code=204)
    async def delete_note(source_id: SourceId, note_id: NoteId) -> Response:
        await ctx.notes.delete(source_id, note_id)
        return Response(status_code=204)

    @router.get("/sources/{id}/conversations")
    async def list_conversations(
        source_id: SourceId,
        limit: int = Query(100, ge=1, le=500),
        cursor: str | None = None,
    ) -> Page[Conversation]:
        """Conversations on the source, most recently active first."""
        offset = _offset(cursor)
        items, more = await ctx.reader.conversations(source_id, limit, offset)
        return Page(items=items, next_cursor=str(offset + len(items)) if more else None)

    @router.post("/sources/{id}/conversations", status_code=201)
    async def create_conversation(source_id: SourceId, body: ConversationCreate) -> Conversation:
        """422 when ``run_id`` names no run, or a run that did not read this source."""
        return await ctx.reader.create(source_id, body.run_id, body.title)

    @router.get("/sources/{id}/conversations/latest")
    async def latest_conversation(
        source_id: SourceId,
        title: str = Query(min_length=1),
        run_id: str | None = None,
    ) -> ConversationDetail | None:
        """The most recently active conversation on the source with exactly this title,
        bound to ``run_id`` (to no run when it is not given), with its exchanges; null
        when there is none. A conversation kept on a topic is found again in one read."""
        return await ctx.reader.latest(source_id, title, run_id)

    @router.get("/conversations/{conversation_id}")
    async def get_conversation(conversation_id: ConversationId) -> ConversationDetail:
        return await ctx.reader.detail(conversation_id)

    @router.delete("/conversations/{conversation_id}", status_code=204)
    async def delete_conversation(conversation_id: ConversationId) -> Response:
        """409 while the conversation is answering a question."""
        await ctx.reader.delete(conversation_id)
        return Response(status_code=204)

    @router.get("/conversations/{conversation_id}/exchanges/{exchange_id}")
    async def get_exchange(conversation_id: ConversationId, exchange_id: str) -> ReaderExchange:
        return await ctx.reader.exchange(conversation_id, exchange_id)

    async def ready(conversation_id: ConversationId, body: AskRequest) -> Session:
        # Runs before the stream opens, so these failures are plain HTTP errors.
        return await ctx.reader.ask(conversation_id, body.question, body.span_ids, body.quote)

    @router.post(
        "/conversations/{conversation_id}/exchanges",
        response_class=EventSourceResponse,
        responses={200: {"model": ReaderStreamEvent}},
    )
    async def ask(session: Annotated[Session, Depends(ready)]) -> AsyncIterable[ServerSentEvent]:
        """Ask a question. 404 for an unknown conversation, 409 while another question is
        being answered or the source is not ready, 422 for span ids outside the source,
        503 when the lineup binds no ``reader`` role. The answer continues and is stored
        if the client disconnects."""
        async for event in session.events():
            yield ServerSentEvent(event=event.event, data=event)

    return router
