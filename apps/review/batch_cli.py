"""``protoneo review batch`` and ``review cohort``: review many submissions, then compare.

    protoneo review batch <dir-or-files...> --program venuex27 [--role reviewer --ack-venue-policy]
    protoneo review batch --resume BATCH_ID
    protoneo review cohort BATCH_ID [--csv cohort.csv] [--rank-by overall_merit]

A batch runs its submissions to the end, ``--concurrency`` at a time (1 by default, since
a single-model node serializes turns anyway). Ctrl-C stops it where it stands; ``--resume``
continues every unfinished item without repeating committed turns.
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
from pathlib import Path

from apps.review.batch import create_batch, discover_inputs, run_batch
from apps.review.cohort import build_cohort, render_cohort, to_csv
from apps.review.jobs import VENUE_POLICY
from apps.review.manifest import manifest
from apps.review.programs import PolicyAck
from protoneo.sdk import KernelContext, ProtoNeoError, now_iso, open_kernel

__all__ = ["batch_command", "cohort_command"]


class BatchCommand:
    name = "batch"
    help = "Review a batch of submissions with one program"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("inputs", nargs="*", type=Path, help="files, folders or packets")
        parser.add_argument("--program", help="program id")
        parser.add_argument("--resume", metavar="BATCH_ID", help="continue a stopped batch")
        parser.add_argument(
            "--role",
            default="author",
            choices=["author", "advisor", "reviewer", "organizer", "instructor"],
        )
        parser.add_argument(
            "--ack-venue-policy",
            action="store_true",
            help=f"acknowledge the venue-policy warning: {VENUE_POLICY.text}",
        )
        parser.add_argument("--seed", type=int, default=0)
        parser.add_argument("--concurrency", type=int, default=1)
        parser.add_argument("--label", default="")
        parser.add_argument("--lineup", default=None, help="lineup name (or PROTONEO_LINEUP)")
        parser.add_argument("--csv", type=Path, help="write the cohort CSV here at the end")

    def run(self, args: argparse.Namespace) -> int:
        if bool(args.resume) == bool(args.inputs) or (args.inputs and not args.program):
            print("batch: give inputs and --program, or --resume BATCH_ID", file=sys.stderr)
            return 2
        return asyncio.run(_batch(args))


class CohortCommand:
    name = "cohort"
    help = "Show the ranked cohort table of a batch"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("batch_id")
        parser.add_argument("--csv", type=Path, help="write the cohort CSV here")
        parser.add_argument("--rank-by", help="ordered criterion to rank by")
        parser.add_argument("--lineup", default=None)

    def run(self, args: argparse.Namespace) -> int:
        return asyncio.run(_cohort(args))


batch_command = BatchCommand()
cohort_command = CohortCommand()


def _say(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


async def _batch(args: argparse.Namespace) -> int:
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=args.lineup)
    try:
        if args.resume:
            batch_id = args.resume
        else:
            ack = None
            if args.ack_venue_policy:
                ack = PolicyAck(acknowledged_at=now_iso(), text_version=VENUE_POLICY.text_version)
            batch = await create_batch(
                ctx, args.program, discover_inputs(args.inputs), label=args.label,
                role=args.role, seed=args.seed, policy_ack=ack,
            )  # fmt: skip
            batch_id = batch.batch_id
        _say(f"batch {batch_id}; resume with: protoneo review batch --resume {batch_id}")
        task = asyncio.ensure_future(run_batch(ctx, batch_id, concurrency=args.concurrency,
                                               say=_say))  # fmt: skip
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, task.cancel)
        try:
            items = await task
        except asyncio.CancelledError:
            _say(f"batch: interrupted; resume with: protoneo review batch --resume {batch_id}")
            return 130
        return await _print_cohort(ctx, batch_id, args.csv, None, failed=any(
            i.status != "completed" for i in items))  # fmt: skip
    except ProtoNeoError as exc:
        _say(f"batch: {exc}")
        return 1
    finally:
        await ctx.close()


async def _cohort(args: argparse.Namespace) -> int:
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=args.lineup)
    try:
        return await _print_cohort(ctx, args.batch_id, args.csv, args.rank_by, failed=False)
    except ProtoNeoError as exc:
        _say(f"cohort: {exc}")
        return 1
    finally:
        await ctx.close()


async def _print_cohort(
    ctx: KernelContext, batch_id: str, csv_path: Path | None, rank_by: str | None, *,
    failed: bool,
) -> int:  # fmt: skip
    cohort = await build_cohort(ctx, batch_id, rank_by=rank_by)
    print(render_cohort(cohort))
    if csv_path is not None:
        csv_path.write_text(to_csv(cohort), encoding="utf-8")
        _say(f"wrote {csv_path}")
    return 1 if failed else 0
