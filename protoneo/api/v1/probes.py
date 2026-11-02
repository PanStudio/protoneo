"""Probe routes: interviews over a run's record (architecture §10.1, §16).

An interview is one out-of-protocol ``interview`` turn. It may emit only
``answer`` and ``note`` events, so it never changes a stance or a decision.
The request waits for the answer; the turn's events also reach the run's
event stream.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from protoneo.api.v1.schemas import RunId
from protoneo.core.spec import Citation
from protoneo.probes.interview import InterviewAnswer
from protoneo.runtime.context import KernelContext

__all__ = ["InterviewRequest", "probes_router"]


class InterviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_id: str
    question: str = Field(min_length=1, max_length=4000)
    as_of: int | None = Field(default=None, ge=0)
    about: str | None = None
    """The ledger event the question is about, such as a crux claim."""
    citations: list[Citation] = []
    """Source passages the question is about. Each quote is verified."""


def probes_router(ctx: KernelContext) -> APIRouter:
    router = APIRouter(tags=["probes"])

    @router.post("/runs/{id}/interviews")
    async def interview(run_id: RunId, body: InterviewRequest) -> InterviewAnswer:
        """Ask one participant a question as of a point in the record."""
        return await ctx.interviews.interview(
            run_id, body.participant_id, body.question, as_of_seq=body.as_of, about=body.about,
            passages=body.citations,
        )  # fmt: skip

    return router
