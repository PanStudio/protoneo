"""``protoneo decide``: weigh a decision record with a panel, advocates and a judge.

    protoneo decide <file> --option A="Postgres table" --option B --option C [--seed N]
    protoneo decide --resume <run_id>
    protoneo decide --report <run_id>

The summary goes to stdout: the decisions with their distributions, the verified cost,
risk and inconsistency claims, and the report path. SIGINT stops the run where it stands;
``--resume`` finishes it later.
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
import time
from pathlib import Path

from apps.decision.manifest import manifest
from apps.decision.orchestrate import DecisionResult, decide_file, finish_run, resume_run
from apps.decision.policy import TAGS
from apps.decision.program import parse_options
from protoneo.sdk import KernelContext, ProtoNeoError, open_kernel

__all__ = ["DecideCommand", "command", "render_summary"]

_SHOWN_TAGS = {"cost", "risk", "inconsistency"} & set(TAGS)


class DecideCommand:
    name = "decide"
    help = "Weigh a decision record with assessors, one advocate per option and a judge"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("file", nargs="?", help="decision record to weigh")
        parser.add_argument(
            "--option", action="append", default=[], metavar="ID[=LABEL]",
            help="an option the record considers; give two or more",
        )  # fmt: skip
        parser.add_argument("--program", default="adr", help="decision program id")
        parser.add_argument("--lineup", default=None, help="lineup name (or PROTONEO_LINEUP)")
        parser.add_argument("--seed", type=int, default=0, help="run seed")
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--resume", metavar="RUN_ID", help="continue an interrupted run")
        group.add_argument("--report", metavar="RUN_ID", help="rebuild the report of a run")

    def run(self, args: argparse.Namespace) -> int:
        if (args.file is None) == (args.resume is None and args.report is None):
            print("decide: give a file, or --resume RUN_ID, or --report RUN_ID", file=sys.stderr)
            return 2
        try:
            return asyncio.run(_main(args))
        except ProtoNeoError as exc:
            print(f"decide: {exc}", file=sys.stderr)
            return 1


command = DecideCommand()


async def _main(args: argparse.Namespace) -> int:
    options = parse_options(args.option) if args.file else []
    started = time.monotonic()
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=args.lineup)
    task = asyncio.current_task()
    if task is not None:
        asyncio.get_running_loop().add_signal_handler(signal.SIGINT, task.cancel)
    try:
        result = await _dispatch(ctx, args, options)
    except asyncio.CancelledError:
        print("decide: interrupted; resume with --resume RUN_ID (see protoneo runs)",
              file=sys.stderr)  # fmt: skip
        return 130
    finally:
        await ctx.close()
    print(render_summary(result, time.monotonic() - started))
    return 0 if result.status == "completed" else 1


async def _dispatch(ctx: KernelContext, args: argparse.Namespace, options: list) -> DecisionResult:  # type: ignore[type-arg]
    if args.resume:
        return await resume_run(ctx, args.resume)
    if args.report:
        return await finish_run(ctx, args.report)
    return await decide_file(
        ctx, Path(args.file).expanduser().resolve(), options=options,
        program_id=args.program, seed=args.seed,
    )  # fmt: skip


def render_summary(result: DecisionResult, seconds: float) -> str:
    record = result.record
    lines = [f"run {result.run_id}: {result.status} ({result.stop_reason or '-'}), {seconds:.0f}s"]
    for cid, ev in record.decisions.items():
        dist = ev.ext.get("distribution", {})
        tie = f" tie {ev.ext['tie']}" if ev.ext.get("tie") else ""
        lines.append(f"  decision {cid} = {ev.value}{tie}  distribution {dist}")
    for ev in record.ledger.events:
        if ev.kind != "decision" or ev.speaker == "system":
            continue
        lines.append(f"  judge {ev.criterion_id} = {ev.value}: {_short(ev.text)}")
    for ev in record.ledger.valid_claims():
        if set(ev.tags) & _SHOWN_TAGS and ev.verification == "verified":
            lines.append(f"  verified {'/'.join(ev.tags)} {ev.event_id} {ev.speaker}: "
                         f"{_short(ev.text)}")  # fmt: skip
    models = sorted({p.model for p in record.spec.participants if p.model})
    lines.append(f"  models {', '.join(models)}")
    if result.report_path is not None:
        lines.append(f"  report {result.report_path} ({result.report_status})")
    return "\n".join(lines)


def _short(text: str, limit: int = 160) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"
