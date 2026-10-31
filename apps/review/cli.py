"""``protoneo review``: review one document on the kernel, resume a run, or rebuild outputs.

    protoneo review <file> --program adaptive_venue --lineup lab-dev [--seed N]
    protoneo review --resume <run_id>
    protoneo review --report <run_id>
    protoneo review program import --cfp <url-or-file> --form <file> [--id ID] [--base ID]
    protoneo review program confirm <id>
    protoneo review program list
    protoneo review program show <id>
    protoneo review compliance <files-or-packets...> --program <id>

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
from typing import Any

from apps.review.batch_cli import batch_command, cohort_command
from apps.review.compliance_cli import compliance_command
from apps.review.form_cli import command as form_command
from apps.review.manifest import manifest
from apps.review.orchestrate import ReviewResult, finish_run, resume_run, review_file
from apps.review.program_cli import program_main
from apps.review.progress import Progress
from apps.review.render import render_summary
from protoneo.sdk import KernelContext, open_kernel

__all__ = ["ReviewCommand", "command"]


class ReviewCommand:
    name = "review"
    help = "Review a document with a panel, resume a review run, or rebuild its outputs"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "file",
            nargs="?",
            help="document to review, or one of: program, batch, cohort, compliance, form",
        )
        # Everything after the first positional: program subcommands, or review
        # options written after the file, which ``run`` parses again.
        parser.add_argument("rest", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
        _review_options(parser)

    def run(self, args: argparse.Namespace) -> int:
        if args.file == "program":
            return program_main(args.rest)
        if args.file in _SUBCOMMANDS:
            sub = _SUBCOMMANDS[args.file]
            parser = argparse.ArgumentParser(
                prog=f"protoneo review {sub.name}", description=sub.help
            )
            sub.add_arguments(parser)
            return int(sub.run(parser.parse_args(args.rest)))
        if args.rest:
            tail = argparse.ArgumentParser(prog="protoneo review <file>")
            _review_options(tail)
            tail.parse_args(args.rest, namespace=args)
        if args.file is not None:
            args.file = Path(args.file)
        if (args.file is None) == (args.resume is None and args.report is None):
            print("review: give a file, or --resume RUN_ID, or --report RUN_ID", file=sys.stderr)
            return 2
        return asyncio.run(_main(args))


command = ReviewCommand()

_SUBCOMMANDS: dict[str, Any] = {
    c.name: c for c in (batch_command, cohort_command, compliance_command, form_command)
}


def _review_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--program", default="adaptive_venue", help="program id")
    parser.add_argument("--lineup", default=None, help="lineup name (or PROTONEO_LINEUP)")
    parser.add_argument("--seed", type=int, default=0, help="run seed")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--resume", metavar="RUN_ID", help="continue an interrupted run")
    group.add_argument("--report", metavar="RUN_ID", help="rebuild the report of a run")


async def _main(args: argparse.Namespace) -> int:
    started = time.monotonic()
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=args.lineup)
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
