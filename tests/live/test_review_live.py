"""Live: ``protoneo review`` on a real PDF against the gateway, through the CLI (M1).

Runs the whole path in a subprocess: Docling ingest, casting from the lineup,
sequence[independent, moderated_debate, synthesize], kernel decisions, the
author report and the metrics. The record lands in the real store under
``$PROTONEO_HOME``. The input is ``PROTONEO_LIVE_INPUT`` or the first PDF in
``$PROTONEO_HOME/inputs/``. Expect several minutes.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from protoneo.llm.lineup import Lineup
from protoneo.runtime.record import RunRecord, load_record
from protoneo.store import Store
from protoneo.store.paths import db_path

TIMEOUT_S = 3600
CRITERIA = ["overall_merit", "soundness", "novelty", "presentation"]


def _input(live_inputs: Path) -> Path:
    chosen = os.environ.get("PROTONEO_LIVE_INPUT")
    if chosen:
        return Path(chosen).expanduser()
    pdfs = sorted(live_inputs.glob("*.pdf"))
    if not pdfs:
        pytest.skip(f"no PDF in {live_inputs}")
    return pdfs[0]


async def _record(run_id: str) -> RunRecord:
    store = await Store.open(db_path())
    try:
        return await load_record(store, run_id)
    finally:
        await store.close()


def _table(markdown: str) -> dict[str, str]:
    section = markdown.split("## Decisions", 1)[1].split("\n## ", 1)[0]
    rows = [r for r in section.splitlines() if r.startswith("| ") and "---" not in r][1:]
    cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
    return {c[0]: c[1] for c in cells}


def test_review_cli_live(live_inputs: Path) -> None:
    lineup_name = os.environ.get("PROTONEO_LINEUP", "lab-dev")
    cmd = [sys.executable, "-m", "protoneo.cli", "review", str(_input(live_inputs)),
           "--program", "adaptive_venue", "--lineup", lineup_name]  # fmt: skip
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    print(done.stdout)
    assert done.returncode == 0, done.stderr[-4000:]
    match = re.search(r"^Run (run_\w+): ", done.stdout, re.M)
    assert match, done.stdout
    record = asyncio.run(_record(match.group(1)))

    assert record.run.status == "completed"
    decisions = record.decisions
    assert list(decisions) == CRITERIA
    assert all(ev.value is not None for ev in decisions.values())
    debated = any(t.phase == "debate" for t in record.turns)
    assert debated or "moderated_debate:consensus" in (record.run.stop_reason or "")
    assert record.metrics.citation_verification_rate is not None

    out = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser() / "reports"
    report = (out / record.run.run_id / "author_report.md").read_text(encoding="utf-8")
    table = _table(report)
    for cid, ev in decisions.items():
        crit = record.spec.criterion(cid)
        label = crit.scale.label_for(ev.value)
        shown = f"{ev.value} ({label})" if label and label != str(ev.value) else str(ev.value)
        assert table[crit.title] == shown

    lineup = Lineup.load(lineup_name)
    summary = json.loads((out / record.run.run_id / "summary.json").read_text(encoding="utf-8"))
    fast, big = lineup.resolve("panel.technical"), lineup.resolve("synthesizer")
    assert fast.node == big.node
    assert summary["model_loads"][fast.node] == [fast.route, big.route]
