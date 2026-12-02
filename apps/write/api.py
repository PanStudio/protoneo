"""Write sessions, Review handoff, durable live stream, and re-review."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from apps.write.bridge import Weakness, build_task, weaknesses
from apps.write.errors import StaleManuscript
from apps.write.models import (
    BrowseResult,
    CreateSession,
    CreateTurn,
    DiffView,
    FromReview,
    Session,
    SessionSummary,
    SetVerdict,
    StreamEnd,
    Turn,
    Verification,
    VerifyRequest,
    WriteEvent,
    Writers,
    WriterView,
)
from apps.write.preflight import DEFAULT_WRITER, MAIN_AGENT
from apps.write.service import WriteService
from apps.write.verify import verify
from apps.write.workspace import browse, file_sha256, validate_workspace
from protoneo.sdk import Conflict, KernelContext


class ReviewPreview(BaseModel):
    run_id: str
    active_file: str
    selected_weakness_ids: list[str]
    task_prompt: str
    weaknesses: list[Weakness]
    source_match: bool | None
    review_source_ids: list[str]
    active_file_sha256: str


class PreviewRequest(BaseModel):
    session_id: str
    run_id: str
    weakness_ids: list[str] = Field(min_length=1, max_length=20)


async def _preview(service: WriteService, body: PreviewRequest) -> ReviewPreview:
    session = await service.store.session(body.session_id)
    if session.origin_review_run_id and session.origin_review_run_id != body.run_id:
        raise Conflict("this session belongs to a different Review run")
    available = await weaknesses(service.ctx, body.run_id)
    task = build_task(body.run_id, session.active_file, available, body.weakness_ids)
    state = await service.ctx.runs.state(body.run_id)
    source_ids = state.spec.sources
    hashes = []
    for source_id in source_ids:
        source = await service.ctx.sources.get(source_id)
        hashes.append(source.content_hash)
    _, active_path = validate_workspace(session.workspace_path, session.active_file)
    active_hash = await asyncio.to_thread(file_sha256, active_path)
    source_match = active_hash in hashes if hashes else None
    if source_match is False:
        task += (
            "\nThe selected local file does not byte-match any ingested Review source. "
            "Confirm it is the corresponding editable manuscript before changing it."
        )
    return ReviewPreview(
        run_id=body.run_id, active_file=session.active_file,
        selected_weakness_ids=body.weakness_ids, task_prompt=task,
        weaknesses=[w for w in available if w.event_id in body.weakness_ids],
        source_match=source_match,
        review_source_ids=source_ids,
        active_file_sha256=active_hash,
    )


def write_router(ctx: KernelContext, service: WriteService) -> APIRouter:
    router = APIRouter()

    @router.get("/browse")
    async def list_workspace(path: str | None = None) -> BrowseResult:
        return await asyncio.to_thread(browse, path)

    @router.post("/sessions", status_code=201)
    async def create_session(body: CreateSession) -> Session:
        return await service.create_session(
            body.workspace_path, body.active_file, body.origin_review_run_id
        )

    @router.get("/sessions")
    async def list_sessions(limit: int = Query(100, ge=1, le=1000)) -> list[Session]:
        return await service.store.sessions(limit)

    @router.get("/sessions/summary")
    async def list_session_summaries(
        limit: int = Query(100, ge=1, le=1000),
    ) -> list[SessionSummary]:
        return await service.store.summaries(limit)

    @router.get("/sessions/{session_id}")
    async def get_session(session_id: str) -> Session:
        return await service.store.session(session_id)

    @router.get("/sessions/{session_id}/turns")
    async def list_turns(session_id: str) -> list[Turn]:
        return await service.store.turns(session_id)

    @router.get("/sessions/{session_id}/verifications")
    async def list_verifications(session_id: str) -> list[Verification]:
        return await service.store.verifications(session_id)

    @router.get("/reviews/{run_id}/weaknesses")
    async def get_weaknesses(run_id: str) -> list[Weakness]:
        return await weaknesses(ctx, run_id)

    @router.post("/from-review/preview")
    async def preview(body: PreviewRequest) -> ReviewPreview:
        return await _preview(service, body)

    @router.post("/from-review", status_code=202)
    async def from_review(body: FromReview) -> Turn:
        data = await _preview(service, PreviewRequest.model_validate(body.model_dump()))
        if data.active_file_sha256 != body.expected_file_sha256:
            raise StaleManuscript("the selected file changed after handoff preview")
        await service.store.set_origin_review(body.session_id, body.run_id)
        return await service.submit(
            body.session_id, data.task_prompt, body.weakness_ids,
            expected_file_sha256=body.expected_file_sha256, writer=body.writer,
        )

    @router.post("/turns", status_code=202)
    async def create_turn(body: CreateTurn) -> Turn:
        return await service.submit(body.session_id, body.task, writer=body.writer)

    @router.get("/writers")
    async def list_writers() -> Writers:
        """PanCode agents that may edit a manuscript, and the one a turn uses by default."""
        found = await service.preflight.writers(Path.home())
        ids = {writer.id for writer in found}
        return Writers(
            writers=[WriterView(**vars(writer)) for writer in found],
            default=DEFAULT_WRITER if DEFAULT_WRITER in ids else MAIN_AGENT,
        )

    @router.get("/turns/{turn_id}")
    async def get_turn(turn_id: str) -> Turn:
        return await service.store.turn(turn_id)

    @router.get("/turns/{turn_id}/events")
    async def get_events(turn_id: str, after: int = Query(0, ge=0)) -> list[WriteEvent]:
        await service.store.turn(turn_id)
        return await service.store.events(turn_id, after)

    @router.get("/turns/{turn_id}/diff")
    async def get_diff(turn_id: str) -> DiffView:
        turn = await service.store.turn(turn_id)
        return DiffView(
            turn_id=turn_id, changed_files=turn.changed_files, diff_text=turn.diff_text
        )

    @router.get("/turns/{turn_id}/stream", responses={
        200: {"content": {"text/event-stream": {"schema": WriteEvent.model_json_schema()}}}
    })
    async def stream(turn_id: str, after: int = Query(0, ge=0)) -> StreamingResponse:
        await service.store.turn(turn_id)

        async def events() -> AsyncIterator[str]:
            cursor = after
            while True:
                batch = await service.store.events(turn_id, cursor)
                for item in batch:
                    cursor = item.event_id
                    data = item.model_dump_json()
                    yield f"id: {cursor}\nevent: update\ndata: {data}\n\n"
                turn = await service.store.turn(turn_id)
                if turn.status in ("completed", "failed", "cancelled") and not batch:
                    end = StreamEnd(turn_id=turn_id, status=turn.status)
                    yield f"event: end\ndata: {end.model_dump_json()}\n\n"
                    return
                await asyncio.sleep(0.25)

        return StreamingResponse(events(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
        })

    @router.put("/turns/{turn_id}/verdict")
    async def set_verdict(turn_id: str, body: SetVerdict) -> Turn:
        return await service.store.set_verdict(turn_id, body.verdict)

    @router.post("/turns/{turn_id}/cancel")
    async def cancel(turn_id: str) -> Turn:
        return await service.cancel(turn_id)

    @router.post("/turns/{turn_id}/verify", status_code=202)
    async def verify_turn(turn_id: str, body: VerifyRequest) -> Verification:
        return await verify(ctx, turn_id, body.program_id)

    return router
