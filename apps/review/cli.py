"""``protoneo review``: review one document on the kernel, resume a run, or rebuild outputs.

    protoneo review <file> --program adaptive_venue --lineup lab-dev [--seed N]
    protoneo review --resume <run_id>
    protoneo review --report <run_id>

Progress goes to stderr and the summary to stdout. SIGINT and SIGTERM stop
the run where it stands without marking it failed, so ``--resume`` finishes
it later and re-executes only turns that never committed.
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
import time
from pathlib import Path

from apps.review.orchestrate import ReviewResult, finish_run, resume_run, review_file
from apps.review.policy import ReviewPolicy
from apps.review.progress import Progress
from apps.review.render import render_summary
from protoneo.sdk import KernelContext, open_kernel

__all__ = ["ReviewCommand", "command"]


class ReviewCommand:
    name = "review"
    help = "Review a document with a panel, resume a review run, or rebuild its outputs"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("file", nargs="?", type=Path, help="document to review")
        parser.add_argument("--program", default="adaptive_venue", help="built-in program id")
        parser.add_argument("--lineup", default=None, help="lineup name (or PROTONEO_LINEUP)")
        parser.add_argument("--seed", type=int, default=0, help="run seed")
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--resume", metavar="RUN_ID", help="continue an interrupted run")
        group.add_argument("--report", metavar="RUN_ID", help="rebuild the report of a run")

    def run(self, args: argparse.Namespace) -> int:
        if (args.file is None) == (args.resume is None and args.report is None):
            print("review: give a file, or --resume RUN_ID, or --report RUN_ID", file=sys.stderr)
            return 2
        return asyncio.run(_main(args))


command = ReviewCommand()


async def _main(args: argparse.Namespace) -> int:
    started = time.monotonic()
    ctx = await open_kernel(policies={"review": ReviewPolicy()}, lineup=args.lineup)
    progress = Progress(ctx)
    progress.start()
    _stop_on_signals()
    try:
        result = await _dispatch(ctx, args, progress)
    except asyncio.CancelledError:
        await progress.close()
        run_id = args.resume or progress.run_id
        hint = f"; resume with: protoneo review --resume {run_id}" if run_id else ""
        print(f"review: interrupted{hint}", file=sys.stderr)
        return 130
    finally:
        await progress.close()
        await ctx.close()
    print(render_summary(result, time.monotonic() - started))
    return 0 if result.status == "completed" else 1


async def _dispatch(
    ctx: KernelContext, args: argparse.Namespace, progress: Progress
) -> ReviewResult:
    if args.resume:
        return await resume_run(ctx, args.resume)
    if args.report:
        return await finish_run(ctx, args.report)
    path = Path(args.file).expanduser().resolve()
    progress.say(f"ingesting {path.name}")
    return await review_file(ctx, path, program_id=args.program, seed=args.seed)


def _stop_on_signals() -> None:
    """Cancel the main task on SIGINT or SIGTERM; the run stays resumable."""
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    if task is None:
        return
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, task.cancel)
