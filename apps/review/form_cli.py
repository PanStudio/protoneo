"""``protoneo review form``: fill a venue's offline review file from finished review runs.

    protoneo review form RUN_ID [RUN_ID ...] --form offline.txt --out filled.txt \
        [--answers human.yaml]

Each run fills its submission's block; blocks of other submissions stay as they were.
``--answers`` holds the reviewer's own answers (expertise, confidence) and any override
of a panel answer, under ``all`` and per submission ID. A run whose required answers are
missing is reported by name and skipped; the rest still fill. No model is called.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import yaml

from apps.review.export.offline_forms import fill_offline_form
from apps.review.manifest import manifest
from apps.review.orchestrate import output_dir
from protoneo.sdk import ValidationFailed, open_kernel

__all__ = ["FormCommand", "command"]


class FormCommand:
    name = "form"
    help = "Fill a venue's offline review form from finished review runs"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("run_ids", nargs="+", metavar="RUN_ID")
        parser.add_argument("--form", type=Path, required=True, help="the venue's offline file")
        parser.add_argument("--out", type=Path, required=True, help="filled file to write")
        parser.add_argument("--answers", type=Path, help="YAML of the reviewer's own answers")
        parser.add_argument("--submission", help="submission ID, for a single run only")
        parser.add_argument("--lineup", default=None, help="lineup name (or PROTONEO_LINEUP)")

    def run(self, args: argparse.Namespace) -> int:
        if args.submission and len(args.run_ids) > 1:
            print("form: --submission takes a single RUN_ID", file=sys.stderr)
            return 2
        return asyncio.run(_main(args))


command = FormCommand()


def _answers(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValidationFailed(f"{path} must map 'all' and submission IDs to answers")
    return data


async def _main(args: argparse.Namespace) -> int:
    with open(args.form, encoding="utf-8", newline="") as fh:
        text = fh.read()
    human = _answers(args.answers)
    ctx = await open_kernel(policies={}, manifests=[manifest], lineup=args.lineup)
    failed = 0
    try:
        for run_id in args.run_ids:
            try:
                form = await fill_offline_form(
                    ctx, run_id, text, human=human, submission=args.submission
                )
            except ValidationFailed as exc:
                failed += 1
                print(f"{run_id}: not filled: {exc}", file=sys.stderr)
                continue
            text = form.text
            origins = [f"{a.field_id}={a.origin}" for a in form.answers]
            print(f"{run_id} -> {form.submission}: {', '.join(origins)}")
            audit = output_dir(ctx, run_id) / "offline_form.json"
            audit.parent.mkdir(parents=True, exist_ok=True)
            rows = [a.__dict__ for a in form.answers]
            audit.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    finally:
        await ctx.close()
    with open(args.out, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    print(f"wrote {args.out} ({len(args.run_ids) - failed} of {len(args.run_ids)} filled)")
    return 1 if failed else 0
