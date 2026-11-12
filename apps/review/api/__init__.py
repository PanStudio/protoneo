"""HTTP routes of the review app, mounted by the kernel at ``/api/v1/apps/review``."""

from fastapi import APIRouter

from apps.review.api.agenda import agenda_router
from apps.review.api.aids import aids_router
from apps.review.api.analysis import analysis_router
from apps.review.api.batches import batches_router
from apps.review.api.cohort import cohort_router
from apps.review.api.forms import forms_router
from apps.review.api.jobs import jobs_router
from apps.review.api.programs import programs_router
from apps.review.api.queue import queue_router
from apps.review.api.submissions import submissions_router
from apps.review.api.worksheet import worksheet_router
from apps.review.batch_runner import BatchRunner
from apps.review.queue.scheduler import QueueScheduler
from apps.review.report_worker import ReportWorker
from protoneo.sdk import KernelContext

__all__ = ["review_router"]


def review_router(
    ctx: KernelContext, worker: ReportWorker, runner: BatchRunner, queue: QueueScheduler
) -> APIRouter:
    router = APIRouter()
    router.include_router(programs_router(ctx))
    router.include_router(jobs_router(ctx, worker))
    router.include_router(forms_router(ctx))
    router.include_router(batches_router(ctx, runner))
    router.include_router(cohort_router(ctx))
    router.include_router(submissions_router(ctx))
    router.include_router(analysis_router(ctx))
    router.include_router(aids_router(ctx))
    router.include_router(agenda_router(ctx))
    router.include_router(worksheet_router(ctx, worker))
    router.include_router(queue_router(ctx, worker, queue))
    return router
