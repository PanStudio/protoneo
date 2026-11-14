"""Probe routes: interviews over a run's record (architecture §10.1, §16).

An interview is one out-of-protocol ``interview`` turn. It may emit only
``answer`` and ``note`` events, so it never changes a stance or a decision.
``/interviews`` waits for the answer; ``/interviews/stream`` sends the answer's
text as it is written, then the answer. The turn's events also reach the run's
event stream.
"""

# No ``from __future__ import annotations``: FastAPI must resolve the local
# ``Depends(checked)`` at runtime.
import asyncio
import logging
from collections.abc import AsyncIterable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, RootModel

from protoneo.api.v1.schemas import RunId
from protoneo.core.errors import ProtoNeoError
from protoneo.core.spec import Citation
from protoneo.probes.interview import InterviewAnswer
from protoneo.probes.reader.stream import ParagraphStream
from protoneo.runtime.context import KernelContext

__all__ = ["InterviewRequest", "InterviewStreamEvent", "probes_router"]

log = logging.getLogger(__name__)


class InterviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_id: str
    question: str = Field(min_length=1, max_length=4000)
    as_of: int | None = Field(default=None, ge=0)
    about: str | None = None
    """The ledger event the question is about, such as a crux claim."""
    citations: list[Citation] = []
    """Source passages the question is about. Each quote is verified."""


class InterviewDraft(BaseModel):
    """More text of the answer's ``index``-th event, unchecked until ``done``."""

    event: Literal["draft"] = "draft"
    index: int
    text: str


class InterviewRestart(BaseModel):
    """The participant started its answer over; drop the drafts so far."""

    event: Literal["restart"] = "restart"


class InterviewDone(BaseModel):
    event: Literal["done"] = "done"
    answer: InterviewAnswer


class InterviewError(BaseModel):
    event: Literal["error"] = "error"
    detail: str


_Event = InterviewDraft | InterviewRestart | InterviewDone | InterviewError


class InterviewStreamEvent(RootModel[Annotated[_Event, Field(discriminator="event")]]):
    """One event of an interview stream; ``event`` names its kind."""


def _finish(task: asyncio.Task[InterviewAnswer]) -> _Event:
    try:
        return InterviewDone(answer=task.result())
    except ProtoNeoError as exc:
        return InterviewError(detail=str(exc))
    except Exception:
        log.exception("interview stream failed")
        return InterviewError(detail="The interview stopped on a server error.")


def probes_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["probes"])
    # Answers outlive a closed stream; holding the task keeps it from being collected.
    running: set[asyncio.Task[InterviewAnswer]] = set()

    @router.post("/runs/{id}/interviews")
    async def interview(run_id: RunId, body: InterviewRequest) -> InterviewAnswer:
        """Ask one participant a question as of a point in the record."""
        return await ctx.interviews.interview(
            run_id, body.participant_id, body.question, as_of_seq=body.as_of, about=body.about,
            passages=body.citations,
        )  # fmt: skip

    async def checked(run_id: RunId, body: InterviewRequest) -> tuple[str, InterviewRequest]:
        # Runs before the stream opens, so a bad request is a plain HTTP error.
        await ctx.interviews.check(
            run_id, body.participant_id, body.question, as_of_seq=body.as_of, about=body.about
        )
        return run_id, body

    @router.post(
        "/runs/{id}/interviews/stream",
        response_class=EventSourceResponse,
        responses={200: {"model": InterviewStreamEvent}},
    )
    async def interview_stream(
        asked: Annotated[tuple[str, InterviewRequest], Depends(checked)],
    ) -> AsyncIterable[ServerSentEvent]:
        """Ask one participant; ``draft`` events carry the answer's text as it is written,
        then ``done`` the checked answer. 404 and 422 as for ``/interviews``, before the
        stream opens. The answer is stored if the client disconnects."""
        run_id, body = asked
        queue: asyncio.Queue[_Event | None] = asyncio.Queue()
        drafts = ParagraphStream(items="events")

        def on_token(chunk: str) -> None:
            began = drafts.roots
            pieces = drafts.feed(chunk)
            if began and drafts.roots > began:
                queue.put_nowait(InterviewRestart())
            for index, text in pieces:
                queue.put_nowait(InterviewDraft(index=index, text=text))

        task = asyncio.create_task(ctx.interviews.interview(
            run_id, body.participant_id, body.question, as_of_seq=body.as_of, about=body.about,
            passages=body.citations, on_token=on_token,
        ))  # fmt: skip
        running.add(task)
        task.add_done_callback(running.discard)
        task.add_done_callback(lambda _: queue.put_nowait(None))
        while (item := await queue.get()) is not None:
            yield ServerSentEvent(event=item.event, data=item)
        end = _finish(task)
        yield ServerSentEvent(event=end.event, data=end)

    return router
