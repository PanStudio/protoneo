"""Reading room routes: notes on a source and grounded conversations (D-40).

Notes are private human text anchored to spans; no model ever reads them.
A conversation asks one source questions, optionally against a run's record.
``POST /conversations/{conversation_id}/exchanges`` answers with a
``text/event-stream`` whose ``data:`` lines are ``ReaderStreamEvent`` objects,
discriminated by ``event``: ``started``, then ``status`` and ``delta`` (and
``restart`` when a repair attempt begins), then ``done`` or ``error``.
"""

# Annotations stay eager here: the stream route depends on a closure, which a
# postponed annotation could not resolve.

from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from protoneo.api.v1.schemas import Page, SourceId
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
from protoneo.runtime.context import KernelContext

__all__ = [
    "AskRequest",
    "ConversationCreate",
    "NoteCreate",
    "NoteUpdate",
    "reading_router",
]

ConversationId = Annotated[str, Path(description="Conversation id")]
NoteId = Annotated[str, Path(description="Note id")]


class NoteCreate(BaseModel):
    """A note on the spans ``span_ids`` (none: the whole source) and an optional exact selection."""

    span_ids: list[str] = Field(default=[], max_length=200)
    quote: str | None = Field(default=None, max_length=4000)
    body: str = Field(min_length=1, max_length=20000)


class NoteUpdate(BaseModel):
    body: str = Field(min_length=1, max_length=20000)


class ConversationCreate(BaseModel):
    """``run_id`` binds the conversation to that run's record, which the reader may cite."""

    run_id: str | None = None
    title: str | None = Field(default=None, max_length=200)


class AskRequest(BaseModel):
    """A question, optionally about the spans ``span_ids`` and the exact selection ``quote``."""

    question: str = Field(min_length=1, max_length=4000)
    span_ids: list[str] = Field(default=[], max_length=50)
    quote: str | None = Field(default=None, max_length=4000)


def _pending() -> HTTPException:
    return HTTPException(501, "the reading room backend is not implemented yet")


def _offset(cursor: str | None) -> int:
    """List cursors are offsets; a malformed one is a 422, not a silent restart."""
    if cursor is None:
        return 0
    if not cursor.isdigit():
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
        raise _pending()

    @router.post("/sources/{id}/conversations", status_code=201)
    async def create_conversation(source_id: SourceId, body: ConversationCreate) -> Conversation:
        raise _pending()

    @router.get("/conversations/{conversation_id}")
    async def get_conversation(conversation_id: ConversationId) -> ConversationDetail:
        raise _pending()

    @router.delete("/conversations/{conversation_id}", status_code=204)
    async def delete_conversation(conversation_id: ConversationId) -> Response:
        raise _pending()

    @router.get("/conversations/{conversation_id}/exchanges/{exchange_id}")
    async def get_exchange(conversation_id: ConversationId, exchange_id: str) -> ReaderExchange:
        raise _pending()

    async def ready(conversation_id: ConversationId) -> Conversation:
        raise _pending()

    @router.post(
        "/conversations/{conversation_id}/exchanges",
        response_class=EventSourceResponse,
        responses={200: {"model": ReaderStreamEvent}},
    )
    async def ask(
        body: AskRequest, conversation: Annotated[Conversation, Depends(ready)]
    ) -> AsyncIterable[ServerSentEvent]:
        raise _pending()
        yield  # pragma: no cover

    return router
