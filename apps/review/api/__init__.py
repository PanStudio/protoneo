"""HTTP routes of the review app, mounted by the kernel at ``/api/v1/apps/review``."""

from fastapi import APIRouter

from apps.review.api.jobs import jobs_router
from apps.review.api.programs import programs_router
from apps.review.report_worker import ReportWorker
from protoneo.sdk import KernelContext

__all__ = ["review_router"]


def review_router(ctx: KernelContext, worker: ReportWorker) -> APIRouter:
    router = APIRouter()
    router.include_router(programs_router(ctx))
    router.include_router(jobs_router(ctx, worker))
    return router
