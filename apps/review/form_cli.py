"""``protoneo review form``: fill a venue's offline review file from the reviewers' worksheets.

    protoneo review form ID [ID ...] --form offline.txt --out filled.txt [--submission KEY]

Each ID is a review job or its run. Each fills its submission's block with the answers
the reviewer owns on the job's worksheet, as the worksheet's own export does (D-37): a
panel draft the reviewer has not taken is never written. Blocks of other submissions
stay as they were. A job whose required answers are not the reviewer's yet is reported
by name and skipped; the rest still fill. No model is called.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from apps.review.jobs import JobStore
from apps.review.manifest import manifest
from apps.review.worksheet import Worksheets, section_reviser
from protoneo.sdk import KernelContext, NotFound, ProtoNeoError, open_kernel

__all__ = ["FormCommand", "command"]


class FormCommand:
    name = "form"
    help = "Fill a venue's offline review form from the reviewers' worksheets"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("ids", nargs="+", metavar="ID", help="review job or run IDs")
        parser.add_argument("--form", type=Path, required=True, help="the venue's offline file")
        parser.add_argument("--out", type=Path, required=True, help="filled file to write")
        parser.add_argument("--submission", help="submission ID, for a single ID only")
        parser.add_argument("--lineup", default=None, help="lineup name (or PROTONEO_LINEUP)")

    def run(self, args: argparse.Namespace) -> int:
        if args.submission and len(args.ids) > 1:
            print("form: --submission takes a single ID", file=sys.stderr)
            return 2
        return asyncio.run(_main(args))


command = FormCommand()


async def _job_id(ctx: KernelContext, ref: str) -> str:
    """``ref`` as a job ID: itself when it names a job, else the job of the run it names."""
    jobs = JobStore(ctx)
    try:
        return (await jobs.get(ref)).job_id
    except NotFound:
        return (await jobs.for_run(ref)).job_id


async def _main(args: argparse.Namespace) -> int:
    with open(args.form, encoding="utf-8", newline="") as fh:
        text = fh.read()
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=args.lineup)
    sheets = Worksheets(ctx, section_reviser(ctx))
    failed = 0
    try:
        for ref in args.ids:
            try:
                job_id = await _job_id(ctx, ref)
                _, text = await sheets.export(job_id, text, args.submission)
            except ProtoNeoError as exc:
                failed += 1
                print(f"{ref}: not filled: {exc}", file=sys.stderr)
                continue
            print(f"{ref}: filled from the worksheet of job {job_id}")
    finally:
        await ctx.close()
    with open(args.out, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    print(f"wrote {args.out} ({len(args.ids) - failed} of {len(args.ids)} filled)")
    return 1 if failed else 0
