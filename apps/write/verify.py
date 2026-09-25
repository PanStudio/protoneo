"""Reingest an edited manuscript and launch a linked Review job."""

from __future__ import annotations

from pathlib import Path

from apps.review.jobs import LaunchRequest, launch
from apps.write.models import Verification
from apps.write.store import WriteStore
from apps.write.workspace import validate_workspace
from protoneo.sdk import Conflict, KernelContext, ValidationFailed


async def verify(
    ctx: KernelContext, turn_id: str, program_id: str = "self_check"
) -> Verification:
    if "review" not in ctx.apps:
        raise Conflict("ProtoNeo Review must be installed for verification")
    if program_id not in ("self_check", "advisor_feedback"):
        raise ValidationFailed("verification program must be self_check or advisor_feedback")
    store = WriteStore(ctx)
    turn = await store.turn(turn_id)
    if turn.status != "completed":
        raise Conflict("only a completed Write turn can be verified")
    session = await store.session(turn.session_id)
    modified_manuscript = session.active_file in turn.changed_files or (
        Path(session.active_file).suffix.lower() == ".tex"
        and any(Path(path).suffix.lower() == ".tex" for path in turn.changed_files)
    )
    if not modified_manuscript:
        raise Conflict("the Write turn did not change the selected manuscript")
    if any(item.turn_id == turn_id for item in await store.verifications(turn.session_id)):
        raise Conflict("this Write turn already has a verification review")
    _, target = validate_workspace(session.workspace_path, session.active_file)
    source = await ctx.sources.ingest_file(Path(target))
    if source.status != "ready":
        raise Conflict(f"edited manuscript could not be ingested: {source.error or source.status}")
    job = await launch(ctx, LaunchRequest(
        source_ids=[source.source_id], program_id=program_id, role="author",
        title=f"Revision verification: {target.name}",
    ))
    return await store.add_verification(
        session.session_id, turn_id, source.source_id, job.job_id, job.run_id
    )
