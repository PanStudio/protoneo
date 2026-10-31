"""Review jobs: launch a review of a submission under a program, and read jobs back.

``launch`` validates the program, the sources and the venue-policy gate
(P-04), builds the spec from the program and the lineup, creates and starts
the kernel run, and stores the submission and the job in the app tables.
Job status is derived from the kernel run and the author report; nothing
here duplicates a status the kernel already owns.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from pydantic import BaseModel, Field

from apps.review.orchestrate import APP, build_spec, program_for_run
from apps.review.programs import JobRole, PolicyAck, Program, ReviewJob, Submission
from apps.review.programs.store import ProgramStore
from protoneo.sdk import Conflict, KernelContext, NotFound, RunSpec, ValidationFailed, now_iso

__all__ = [
    "VENUE_POLICY",
    "JobStore",
    "LaunchRequest",
    "PolicyWarning",
    "check_policy_ack",
    "launch",
]


class PolicyWarning(BaseModel):
    """The venue-policy warning a reviewer acknowledges before launch (P-04)."""

    text_version: str
    text: str
    cloud_text: str


VENUE_POLICY = PolicyWarning(
    text_version="p04-2026-09-24",
    text=(
        "Many venues restrict reviewers from uploading submissions to AI services. Check the "
        "reviewing policy of your venue before you continue. Using ProtoNeo does not by itself "
        "satisfy any venue policy. Your acknowledgment is stored with this review and printed "
        "in the report provenance."
    ),
    cloud_text=(
        "This venue program runs on at least one cloud model, so the submission text will be "
        "sent to a cloud provider."
    ),
)


class LaunchRequest(BaseModel):
    source_ids: list[str] = Field(min_length=1)
    program_id: str
    role: JobRole = "author"
    seed: int = 0
    title: str | None = None
    policy_ack: PolicyAck | None = None


def check_policy_ack(
    program: Program, role: JobRole, ack: PolicyAck | None, cloud_models: list[str]
) -> None:
    """P-04: a venue program in the reviewer role needs the acknowledgment, and a venue
    program on cloud models needs the second, cloud acknowledgment."""
    if program.kind != "venue":
        return
    needs_ack = role == "reviewer" or bool(cloud_models)
    if needs_ack and ack is None:
        why = "the reviewer role" if role == "reviewer" else f"cloud models {cloud_models}"
        raise ValidationFailed(
            f"venue program {program.program_id!r} used with {why} needs policy_ack: "
            f"acknowledge the venue-policy warning {VENUE_POLICY.text_version!r} first",
            errors=["policy_ack: missing venue-policy acknowledgment"],
        )
    if ack is not None and ack.text_version != VENUE_POLICY.text_version:
        raise ValidationFailed(
            f"policy_ack acknowledges warning {ack.text_version!r}; the current warning is "
            f"{VENUE_POLICY.text_version!r}",
            errors=["policy_ack.text_version: outdated venue-policy warning"],
        )
    if cloud_models and ack is not None and not ack.cloud_ack:
        raise ValidationFailed(
            f"venue program {program.program_id!r} runs on cloud models {cloud_models}; "
            "policy_ack.cloud_ack must be true",
            errors=["policy_ack.cloud_ack: missing cloud acknowledgment"],
        )


def _cloud_models(ctx: KernelContext, spec: RunSpec) -> list[str]:
    routes = sorted({p.model for p in spec.participants if p.model})
    return [r for r in routes if ctx.llm.capabilities(r).locality == "cloud"]


async def _check_sources(ctx: KernelContext, source_ids: list[str]) -> None:
    for sid in source_ids:
        row = await ctx.sources.get(sid)
        if row.status != "ready":
            raise Conflict(f"source {sid} is {row.status}, not ready")


async def launch(
    ctx: KernelContext,
    req: LaunchRequest,
    *,
    start: bool = True,
    extra_meta: dict[str, Any] | None = None,
) -> ReviewJob:
    """Create the submission, the run and the job, then start the run unless ``start`` is
    false (a batch drives its runs itself). ``extra_meta`` adds to the run spec's meta."""
    program = await ProgramStore(ctx).get(req.program_id)
    if program.status != "confirmed":
        raise Conflict(f"program {req.program_id!r} is a draft; confirm it before launching")
    await _check_sources(ctx, req.source_ids)
    job_id, submission_id = _new_id("job"), _new_id("sub")
    meta: dict[str, Any] = {
        **(extra_meta or {}), "role": req.role, "job_id": job_id, "submission_id": submission_id,
    }  # fmt: skip
    if req.policy_ack is not None:
        meta["policy_ack"] = req.policy_ack.model_dump(mode="json")
    spec = await build_spec(
        ctx, req.source_ids, program=program, seed=req.seed, title=req.title, meta=meta
    )
    check_policy_ack(program, req.role, req.policy_ack, _cloud_models(ctx, spec))
    run = await ctx.runs.create(spec, app=APP)
    stamp = now_iso()
    submission = Submission(
        submission_id=submission_id, program_id=program.program_id, title=spec.title,
        source_ids=list(req.source_ids), created_at=stamp,
    )  # fmt: skip
    job = ReviewJob(
        job_id=job_id, submission_id=submission_id, program_id=program.program_id,
        role=req.role, run_id=run.run_id, policy_ack=req.policy_ack, created_at=stamp,
    )  # fmt: skip
    await JobStore(ctx).insert(submission, job)
    if start:
        await ctx.runs.start(run.run_id)
    return job


class JobStore:
    """Submissions and jobs in ``app_review_submissions`` and ``app_review_jobs``."""

    def __init__(self, ctx: KernelContext) -> None:
        self._ctx = ctx
        self._tables = ctx.store.app(APP)

    async def insert(self, submission: Submission, job: ReviewJob) -> None:
        ack = None if job.policy_ack is None else job.policy_ack.model_dump_json()
        async with self._ctx.store.tx() as tx:
            await self._tables.execute(
                tx,
                "INSERT INTO app_review_submissions "
                "(submission_id, program_id, title, source_ids, created_at) VALUES (?,?,?,?,?)",
                (submission.submission_id, submission.program_id, submission.title,
                 json.dumps(submission.source_ids), submission.created_at),
            )  # fmt: skip
            await self._tables.execute(
                tx,
                "INSERT INTO app_review_jobs (job_id, submission_id, program_id, role, run_id, "
                "policy_ack, created_at) VALUES (?,?,?,?,?,?,?)",
                (job.job_id, job.submission_id, job.program_id, job.role, job.run_id, ack,
                 job.created_at),
            )  # fmt: skip

    async def get(self, job_id: str) -> ReviewJob:
        row = await self._tables.fetchone(
            "SELECT * FROM app_review_jobs WHERE job_id = ?", (job_id,)
        )
        if row is None:
            raise NotFound(f"no review job {job_id!r}")
        return _job(row)

    async def list(self, limit: int = 100) -> list[ReviewJob]:
        rows = await self._tables.fetchall(
            "SELECT * FROM app_review_jobs ORDER BY created_at DESC, job_id DESC LIMIT ?",
            (limit,),
        )
        return [_job(r) for r in rows]

    async def submission(self, submission_id: str) -> Submission:
        row = await self._tables.fetchone(
            "SELECT * FROM app_review_submissions WHERE submission_id = ?", (submission_id,)
        )
        if row is None:
            raise NotFound(f"no submission {submission_id!r}")
        data = dict(row)
        data["source_ids"] = json.loads(data["source_ids"])
        return Submission.model_validate(data)


async def reports_expected(ctx: KernelContext, spec: RunSpec) -> bool:
    """True if the run's program lists any report."""
    return bool((await program_for_run(ctx, spec)).reports)


def _job(row: Any) -> ReviewJob:
    data = dict(row)
    ack = data.pop("policy_ack")
    data["policy_ack"] = None if ack is None else json.loads(ack)
    return ReviewJob.model_validate(data)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:24]}"
