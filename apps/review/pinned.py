"""The lineup a review job launched with (D-43): its writer, judge, summary and report
templates resolve from it, whatever lineup Settings has made active since.

``build_spec`` stores the active lineup's data in the run spec's meta. A run launched
before snapshots existed has none; it resolves from the active lineup, and
``pinned`` says so, so the job page can tell the reader instead of guessing.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from protoneo.sdk import KernelContext, Lineup, RunSpec

__all__ = ["SNAPSHOT_KEY", "pinned", "run_lineup", "snapshot"]

SNAPSHOT_KEY = "lineup_snapshot"
_CACHE = "review_lineups"


def snapshot(lineup: Lineup) -> dict[str, Any]:
    """The lineup as the data of its file, to store with a run."""
    return lineup.model_dump(mode="json", by_alias=True)


def pinned(spec: RunSpec) -> bool:
    return isinstance(spec.meta.get(SNAPSHOT_KEY), dict)


def run_lineup(ctx: KernelContext, spec: RunSpec) -> Lineup | None:
    """The run's own lineup when it stored one, else the active lineup."""
    data = spec.meta.get(SNAPSHOT_KEY)
    if not isinstance(data, dict):
        return ctx.lineup
    # Parsed once per distinct snapshot; job lists read many runs on few lineups.
    seen: dict[str, Lineup] = ctx.app_state.setdefault(_CACHE, {})
    key = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    found = seen.get(key)
    if found is None:
        found = seen[key] = Lineup.model_validate(data)
    return found
