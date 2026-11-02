"""Live: intake analysis on a real PDF against the gateway (D-28, D-29).

Describes the figures and equations, then builds the claims map and the graph, through
the same calls an upload makes. The record lands in the real store under
``$PROTONEO_HOME``, so running it again on the same input reuses what it built. The input
is ``PROTONEO_LIVE_INPUT`` or the first PDF in ``$PROTONEO_HOME/inputs/``.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from apps.review.analysis.worker import analysis_worker
from apps.review.manifest import ReviewApp
from protoneo.runtime.context import build_context
from protoneo.sdk import IngestOptions, vision_options
from protoneo.store.paths import protoneo_home

MIN_VERIFIED = 0.8


def _input(live_inputs: Path) -> Path:
    chosen = os.environ.get("PROTONEO_LIVE_INPUT")
    if chosen:
        return Path(chosen).expanduser()
    pdfs = sorted(live_inputs.glob("*.pdf"))
    if not pdfs:
        pytest.skip(f"no PDF in {live_inputs}")
    return pdfs[0]


async def test_intake_analysis_live(live_inputs: Path) -> None:
    path = _input(live_inputs)
    ctx = await build_context(protoneo_home(), None, manifests=[ReviewApp().manifest()])
    try:
        started = time.monotonic()
        options = IngestOptions(vlm=vision_options(ctx.lineup, ctx.llm, confidential=True))
        source = await ctx.sources.ingest_file(path, options)
        assert source.status == "ready", source.error
        vision = source.meta.get("vision", {})
        parsed_at = time.monotonic()
        analysis = await analysis_worker(ctx).wait(source.source_id)
        done_at = time.monotonic()

        nodes = analysis.nodes
        verified = sum(1 for n in nodes if n.verified)
        print(
            f"\n{path.name}: parse and vision {parsed_at - started:.0f} s, "
            f"analysis {done_at - parsed_at:.0f} s, vision {vision}\n"
            f"status {analysis.status}, model {analysis.model}, {len(nodes)} nodes "
            f"({verified} verified), {len(analysis.edges)} edges, {analysis.dropped} dropped, "
            f"usage {analysis.usage}"
        )
        assert analysis.status == "done", analysis.error
        assert vision.get("described", 0) > 0
        assert nodes and verified / len(nodes) >= MIN_VERIFIED
        assert analysis.edges
    finally:
        await ctx.close()
