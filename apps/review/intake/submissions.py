"""Submissions: the sources under review, and their compliance result.

A submission names one or more sources; the main document comes first. With a
PDF and its LaTeX source together, the PDF goes first so it drives the page
limit and the page view, and claims may cite spans in either. Compliance runs
once every source is parsed and is stored with the submission, so a batch, the
API and the panel prompt all read the same result.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from apps.review.intake.compliance import CHECKS_VERSION, ComplianceResult, check_compliance
from apps.review.programs import Program, Submission
from apps.review.programs.store import ProgramStore
from protoneo.sdk import Conflict, KernelContext, NotFound, ValidationFailed, now_iso

__all__ = [
    "SubmissionStore",
    "compute_compliance",
    "create_submission",
    "ensure_compliance",
    "main_first",
    "new_submission_id",
]

APP = "review"


def new_submission_id() -> str:
    return f"sub_{uuid.uuid4().hex[:24]}"


class SubmissionStore:
    """Rows of ``app_review_submissions``, with the stored compliance result."""

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tables = ctx.store.app(APP)

    async def insert(
        self, tx: Any, submission: Submission, compliance: ComplianceResult | None = None
    ) -> None:
        await self._tables.execute(
            tx,
            "INSERT INTO app_review_submissions (submission_id, program_id, title, source_ids, "
            "created_at, compliance) VALUES (?,?,?,?,?,?)",
            (submission.submission_id, submission.program_id, submission.title,
             json.dumps(submission.source_ids), submission.created_at,
             None if compliance is None else compliance.model_dump_json()),
        )  # fmt: skip

    async def get(self, submission_id: str) -> Submission:
        row = await self._row(submission_id)
        data = {k: row[k] for k in row.keys() if k != "compliance"}
        data["source_ids"] = json.loads(data["source_ids"])
        if not data["title"]:
            data["title"] = (await self._ctx.sources.get(data["source_ids"][0])).title
        return Submission.model_validate(data)

    async def compliance(self, submission_id: str) -> ComplianceResult | None:
        raw = (await self._row(submission_id))["compliance"]
        return None if raw is None else ComplianceResult.model_validate_json(raw)

    async def set_compliance(self, submission_id: str, result: ComplianceResult) -> None:
        async with self._ctx.store.tx() as tx:
            await self._tables.execute(
                tx,
                "UPDATE app_review_submissions SET compliance = ? WHERE submission_id = ?",
                (result.model_dump_json(), submission_id),
            )

    async def _row(self, submission_id: str) -> Any:
        row = await self._tables.fetchone(
            "SELECT * FROM app_review_submissions WHERE submission_id = ?", (submission_id,)
        )
        if row is None:
            raise NotFound(f"no submission {submission_id!r}")
        return row


async def main_first(ctx: KernelContext, source_ids: list[str]) -> list[str]:
    """``source_ids`` with the first PDF moved to the front; otherwise unchanged."""
    for sid in source_ids:
        if (await ctx.sources.get(sid)).mime == "application/pdf":
            return [sid] + [s for s in source_ids if s != sid]
    return list(source_ids)


async def create_submission(
    ctx: KernelContext, program_id: str, source_ids: list[str], *, title: str | None = None
) -> Submission:
    """Store a submission of ``source_ids`` under ``program_id``. The sources may still be
    parsing; compliance runs once they are ready."""
    if not source_ids:
        raise ValidationFailed("a submission needs at least one source")
    await ProgramStore(ctx).get(program_id)
    ordered = await main_first(ctx, list(dict.fromkeys(source_ids)))
    # Without a given title the document's own applies, and it is known only after parsing.
    submission = Submission(
        submission_id=new_submission_id(), program_id=program_id,
        title=title or "", source_ids=ordered, created_at=now_iso(),
    )  # fmt: skip
    async with ctx.store.tx() as tx:
        await SubmissionStore(ctx).insert(tx, submission)
    return submission


async def ensure_compliance(ctx: KernelContext, submission: Submission) -> ComplianceResult:
    """The stored compliance result, running the checks first if they never ran or ran
    before the current ``CHECKS_VERSION``.

    Raises ``Conflict`` while a source is still parsing or failed to parse.
    """
    store = SubmissionStore(ctx)
    stored = await store.compliance(submission.submission_id)
    if stored is not None and stored.version >= CHECKS_VERSION:
        return stored
    program = await ProgramStore(ctx).get(submission.program_id)
    result = await compute_compliance(ctx, program, submission.source_ids)
    await store.set_compliance(submission.submission_id, result)
    return result


async def compute_compliance(
    ctx: KernelContext, program: Program, source_ids: list[str]
) -> ComplianceResult:
    """Run the checks of ``program`` over ``source_ids`` (main first) without storing them."""
    sources = []
    for sid in source_ids:
        row = await ctx.sources.get(sid)
        if row.status != "ready":
            raise Conflict(f"source {sid} is {row.status}; compliance runs once it is ready")
        sources.append((sid, await ctx.sources.spans(sid)))
    return check_compliance(program.program_id, program.venue, sources)
