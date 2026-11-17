"""Review jobs: launch a review of a submission under a program, and read jobs back.

``launch`` validates the program and the sources, builds the spec from the program and
the lineup, creates and starts the kernel run, and stores the submission and the job in
the app tables.
Job status is derived from the kernel run and the author report; nothing
here duplicates a status the kernel already owns.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, Field, model_validator

from apps.review.chair import GateId
from apps.review.intake.compliance import ComplianceResult
from apps.review.intake.submissions import (
    SubmissionStore,
    compute_compliance,
    ensure_compliance,
    main_first,
    new_submission_id,
)
from apps.review.orchestrate import APP, build_spec, program_for_run
from apps.review.programs import JobRole, Program, ReviewJob, Submission
from apps.review.programs.store import ProgramStore
from protoneo.sdk import (
    Conflict,
    EnsembleSpec,
    KernelContext,
    NotFound,
    RunSpec,
    now_iso,
)

MAX_PANELS = 8

__all__ = [
    "MAX_PANELS",
    "JobStore",
    "LaunchRequest",
    "launch",
]


class LaunchRequest(BaseModel):
    """Review new ``source_ids`` (main document first), or an existing ``submission_id``."""

    source_ids: list[str] = []
    submission_id: str | None = None
    program_id: str
    role: JobRole = "author"
    seed: int = 0
    title: str | None = None
    panels: int = Field(default=1, ge=1, le=MAX_PANELS)
    """1 for one panel; k > 1 runs an ensemble of k varied panels (seeds and models) one
    after another, so it takes about k times as long. The job follows the first panel,
    which alone gets the report; the others feed the agreement statistics."""
    chair: bool = False
    """Seat the user as the run's human chair (D-31). The UI asks for it by default; unattended
    callers (batches, the Write verify path) never do."""
    gates: list[GateId] = []
    """Where the run holds for the chair. Needs ``chair``."""

    @model_validator(mode="after")
    def _one_input(self) -> LaunchRequest:
        if bool(self.source_ids) == (self.submission_id is not None):
            raise ValueError("give source_ids or submission_id, not both and not neither")
        if self.gates and not self.chair:
            raise ValueError("gates hold the run for a chair, so they need chair")
        if self.chair and self.panels > 1:
            raise ValueError(
                "an ensemble runs without a chair: an intervention in one panel would break "
                "the independence the agreement statistics rely on"
            )
        return self


async def _check_sources(ctx: KernelContext, source_ids: list[str]) -> None:
    for sid in source_ids:
        row = await ctx.sources.get(sid)
        if row.status != "ready":
            raise Conflict(f"source {sid} is {row.status}, not ready")


async def _intake(
    ctx: KernelContext, req: LaunchRequest, program: Program
) -> tuple[Submission | None, list[str], ComplianceResult]:
    """The existing submission (if any), its sources and its compliance result."""
    if req.submission_id is None:
        await _check_sources(ctx, req.source_ids)
        source_ids = await main_first(ctx, list(dict.fromkeys(req.source_ids)))
        return None, source_ids, await compute_compliance(ctx, program, source_ids)
    existing = await SubmissionStore(ctx).get(req.submission_id)
    if existing.program_id != program.program_id:
        raise Conflict(
            f"submission {existing.submission_id} belongs to program {existing.program_id!r}"
        )
    await _check_sources(ctx, existing.source_ids)
    return existing, existing.source_ids, await ensure_compliance(ctx, existing)


async def launch(
    ctx: KernelContext,
    req: LaunchRequest,
    *,
    start: bool = True,
    extra_meta: dict[str, Any] | None = None,
) -> ReviewJob:
    """Create the submission (unless the request names one), run its compliance checks,
    create the run and the job, then start the run unless ``start`` is false (a batch
    drives its runs itself). For ``panels`` > 1 it creates the ensemble's runs and starts
    none of them; the caller runs the ensemble (``ctx.ensembles.run``). ``extra_meta``
    adds to the run spec's meta. The panel sees the compliance result in its rules; it
    never enters the ledger."""
    program = await ProgramStore(ctx).get(req.program_id)
    if program.status != "confirmed":
        raise Conflict(f"program {req.program_id!r} is a draft; confirm it before launching")
    existing, source_ids, compliance = await _intake(ctx, req, program)
    job_id = _new_id("job")
    submission_id = existing.submission_id if existing else new_submission_id()
    meta: dict[str, Any] = {
        **(extra_meta or {}), "role": req.role, "job_id": job_id, "submission_id": submission_id,
    }  # fmt: skip
    title = req.title or (existing.title if existing else None)
    spec = await build_spec(
        ctx, source_ids, program=program, seed=req.seed, title=title, meta=meta,
        compliance=compliance.model_dump(mode="json"), chair=req.chair, gates=req.gates,
    )  # fmt: skip
    if req.panels > 1:
        ensemble = await ctx.ensembles.create(EnsembleSpec(base=spec, k=req.panels), app=APP)
        run_id = ensemble.run_ids[0]
    else:
        run_id = (await ctx.runs.create(spec, app=APP)).run_id
    stamp = now_iso()
    submission = existing or Submission(
        submission_id=submission_id, program_id=program.program_id, title=spec.title,
        source_ids=source_ids, created_at=stamp,
    )  # fmt: skip
    job = ReviewJob(
        job_id=job_id, submission_id=submission_id, program_id=program.program_id,
        role=req.role, run_id=run_id, created_at=stamp,
    )  # fmt: skip
    await JobStore(ctx).insert(job, None if existing else submission, compliance)
    if start and req.panels == 1:
        await ctx.runs.start(run_id)
    return job


class JobStore:
    """Submissions and jobs in ``app_review_submissions`` and ``app_review_jobs``."""

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tables = ctx.store.app(APP)

    async def insert(
        self,
        job: ReviewJob,
        submission: Submission | None = None,
        compliance: ComplianceResult | None = None,
    ) -> None:
        """Insert ``job``, and ``submission`` with its compliance when it is new."""
        async with self._ctx.store.tx() as tx:
            if submission is not None:
                await SubmissionStore(self._ctx).insert(tx, submission, compliance)
            await self._tables.execute(
                tx,
                "INSERT INTO app_review_jobs (job_id, submission_id, program_id, role, run_id, "
                "created_at) VALUES (?,?,?,?,?,?)",
                (job.job_id, job.submission_id, job.program_id, job.role, job.run_id,
                 job.created_at),
            )  # fmt: skip

    async def get(self, job_id: str) -> ReviewJob:
        row = await self._tables.fetchone(
            "SELECT * FROM app_review_jobs WHERE job_id = ?", (job_id,)
        )
        if row is None:
            raise NotFound(f"no review job {job_id!r}")
        return _job(row)

    async def for_run(self, run_id: str) -> ReviewJob:
        row = await self._tables.fetchone(
            "SELECT * FROM app_review_jobs WHERE run_id = ?", (run_id,)
        )
        if row is None:
            raise NotFound(f"no review job for run {run_id!r}")
        return _job(row)

    async def get_many(self, job_ids: Sequence[str]) -> dict[str, ReviewJob]:
        """The jobs found among ``job_ids``, keyed by ID."""
        unique = list(dict.fromkeys(job_ids))
        if not unique:
            return {}
        marks = ", ".join("?" for _ in unique)
        rows = await self._tables.fetchall(
            f"SELECT * FROM app_review_jobs WHERE job_id IN ({marks})", unique
        )
        return {str(r["job_id"]): _job(r) for r in rows}

    async def list(self, limit: int = 100) -> list[ReviewJob]:
        rows = await self._tables.fetchall(
            "SELECT * FROM app_review_jobs ORDER BY created_at DESC, job_id DESC LIMIT ?",
            (limit,),
        )
        return [_job(r) for r in rows]

    async def submission(self, submission_id: str) -> Submission:
        return await SubmissionStore(self._ctx).get(submission_id)


async def reports_expected(ctx: KernelContext, spec: RunSpec) -> bool:
    """True if the run's program lists any report."""
    return bool((await program_for_run(ctx, spec)).reports)


def _job(row: Any) -> ReviewJob:
    data = dict(row)
    data.pop("policy_ack", None)
    return ReviewJob.model_validate(data)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:24]}"
