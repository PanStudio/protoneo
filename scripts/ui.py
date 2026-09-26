#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["nodejs-wheel==24.19.0"]
# ///
"""Run frontend tasks with a pinned, uv-provisioned Node runtime."""

from __future__ import annotations

import argparse
from pathlib import Path

from nodejs_wheel import npm

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
TASKS = (
    "install",
    "build",
    "dev",
    "preview",
    "typecheck",
    "lint",
    "test",
    "check",
    "e2e",
    "browsers",
    "api-types",
)


def invoke(*args: str) -> None:
    npm(["--prefix", str(UI), *args], cwd=ROOT, return_completed_process=True, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    extra = args.args[1:] if args.args[:1] == ["--"] else args.args
    if args.task == "install":
        invoke("ci", *extra)
    elif args.task == "check":
        invoke("run", "typecheck")
        invoke("run", "lint")
        invoke("run", "test", "--", "--run", *extra)
    elif args.task == "browsers":
        invoke("run", "browsers", "--", *extra)
    elif args.task == "api-types":
        invoke(
            "run",
            "api:types",
            "--",
            *(extra or ["ui/openapi.json", "-o", "ui/src/kernel/api/schema.d.ts"]),
        )
    else:
        invoke("run", args.task, "--", *extra)


if __name__ == "__main__":
    main()
