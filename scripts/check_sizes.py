#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Enforce size limits (rule 17) on target code.

Python modules in target packages warn above 500 lines and fail above 600.
Vue SFCs under ui/src/kernel and ui/src/apps fail above 400 lines.
Exit status is 1 when any file fails.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PY_TARGETS = (
    "protoneo/core",
    "protoneo/store",
    "protoneo/sources",
    "protoneo/ledger",
    "protoneo/llm",
    "protoneo/tools",
    "protoneo/participants",
    "protoneo/protocols",
    "protoneo/policy",
    "protoneo/casting",
    "protoneo/probes",
    "protoneo/ensemble",
    "protoneo/runtime",
    "protoneo/eval",
    "protoneo/sdk",
    "protoneo/api",
    "protoneo/cli.py",
    "apps/review",
    "apps/decision",
    "apps/write",
)
SFC_TARGETS = ("ui/src/kernel", "ui/src/apps")

# Legacy modules inside target paths that were already oversized when the gate
# was introduced (S0.01). The slice that evolves or deletes each one removes it.
FROZEN_OVERSIZE = frozenset(
    {
        "protoneo/api/routes.py",
        "protoneo/llm/benchmark.py",
        "protoneo/llm/client.py",
        "protoneo/llm/discovery.py",
        "protoneo/llm/settings.py",
    }
)

PY_WARN, PY_FAIL, SFC_FAIL = 500, 600, 400


def _files(targets: tuple[str, ...], suffix: str) -> list[Path]:
    found: list[Path] = []
    for target in targets:
        path = REPO_ROOT / target
        if path.is_file() and path.suffix == suffix:
            found.append(path)
        elif path.is_dir():
            found.extend(p for p in path.rglob(f"*{suffix}") if "node_modules" not in p.parts)
    return sorted(found)


def _line_count(path: Path) -> int:
    with path.open("rb") as handle:
        return sum(1 for _ in handle)


def check() -> tuple[list[str], list[str]]:
    warnings: list[str] = []
    failures: list[str] = []
    for path in _files(PY_TARGETS, ".py"):
        rel = path.relative_to(REPO_ROOT).as_posix()
        lines = _line_count(path)
        if rel in FROZEN_OVERSIZE:
            continue
        if lines > PY_FAIL:
            failures.append(f"{rel}: {lines} lines (limit {PY_FAIL})")
        elif lines > PY_WARN:
            warnings.append(f"{rel}: {lines} lines (target {PY_WARN})")
    for path in _files(SFC_TARGETS, ".vue"):
        rel = path.relative_to(REPO_ROOT).as_posix()
        lines = _line_count(path)
        if lines > SFC_FAIL:
            failures.append(f"{rel}: {lines} lines (limit {SFC_FAIL})")
    return warnings, failures


def main() -> int:
    warnings, failures = check()
    for line in warnings:
        print(f"WARN {line}")
    for line in failures:
        print(f"FAIL {line}")
    print(f"check_sizes: {len(failures)} failing, {len(warnings)} warnings")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
