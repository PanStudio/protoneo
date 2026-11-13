#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Run the repository's locked Python and frontend checks with uv."""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-ui", action="store_true", help="Run Python checks only")
    args = parser.parse_args()
    commands = [
        ["uv", "lock", "--check"],
        *[
            ["uv", "lock", "--check", "--script", str(path)]
            for path in sorted((ROOT / "scripts").glob("*.py"))
        ],
        [
            "uv",
            "run",
            "--locked",
            "ruff",
            "check",
            "protoneo",
            "apps",
            "tests",
            "scripts",
            "hatch_build.py",
        ],
        ["uv", "run", "--locked", "lint-imports"],
        ["uv", "run", "--locked", "mypy"],
        ["uv", "run", "--locked", "scripts/check_sizes.py"],
        ["uv", "run", "--locked", "pytest", "-q"],
    ]
    if not args.skip_ui:
        commands += [
            ["uv", "run", "--locked", "scripts/ui.py", "install"],
            ["uv", "run", "--locked", "scripts/gen_api.py", "--check"],
            ["uv", "run", "--locked", "scripts/ui.py", "check"],
            ["uv", "run", "--locked", "scripts/ui.py", "build"],
            ["uv", "run", "--locked", "scripts/check_bundles.py"],
        ]
    for command in commands:
        print("+", " ".join(command), flush=True)
        subprocess.run(
            command,
            cwd=ROOT,
            check=True,
            env={key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"},
        )


if __name__ == "__main__":
    main()
