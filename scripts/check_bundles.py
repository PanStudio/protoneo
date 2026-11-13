#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Enforce frontend bundle budgets and entry-chunk isolation guardrails."""

from __future__ import annotations

import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "ui" / "dist" / "assets"
BASELINE_ENTRY_GZ_KB = 55.27
MAX_ENTRY_GROWTH_GZ_KB = 40.0
ENTRY_BUDGET_GZ_KB = BASELINE_ENTRY_GZ_KB + MAX_ENTRY_GROWTH_GZ_KB
FORBIDDEN_IN_ENTRY = ("katex", "shiki", "markdown-it", "markdownit", "pdf.worker")


def _gzip_kb(data: bytes) -> float:
    return round(len(gzip.compress(data, compresslevel=6)) / 1024.0, 2)


def main() -> int:
    if not ASSETS.is_dir():
        print("FAIL ui/dist/assets is missing; run scripts/ui.py build first")
        return 1
    js_files = sorted([*ASSETS.glob("*.js"), *ASSETS.glob("*.mjs")])
    entry = next((p for p in js_files if p.name.startswith("index-")), None)
    if entry is None:
        print("FAIL entry chunk index-*.js not found")
        return 1

    entry_bytes = entry.read_bytes()
    entry_gz = _gzip_kb(entry_bytes)
    lower = entry_bytes.lower()
    failures: list[str] = []

    if entry_gz > ENTRY_BUDGET_GZ_KB:
        failures.append(
            f"entry chunk {entry.name} is {entry_gz} KB gzip "
            f"(limit {ENTRY_BUDGET_GZ_KB:.2f} KB, baseline {BASELINE_ENTRY_GZ_KB} KB + 40 KB)"
        )
    for marker in FORBIDDEN_IN_ENTRY:
        if marker.encode("utf-8") in lower:
            failures.append(f"entry chunk {entry.name} contains forbidden payload {marker!r}")

    for msg in failures:
        print(f"FAIL {msg}")
    delta = entry_gz - BASELINE_ENTRY_GZ_KB
    print(
        f"check_bundles: entry={entry.name} ({entry_gz} KB gzip, {delta:+.2f} KB vs baseline), "
        f"{len(failures)} failing"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
