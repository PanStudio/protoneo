"""Live (D-43): two seats on two models of one single-resident node, over kestrel.pdf.

The lineup is lab-mix plus a gemma model on gpu, written to a temporary home
with its own database. Seat one runs gemma, seat two and the synthesizer run
qwopus, so gpu ends the test on the model it had. The node gate must load each
model once (one swap in the step), never overlap them, and record its waits as turn_waiting
events. Needs PROTONEO_LINEUP=lab-mix and kestrel.pdf under $PROTONEO_HOME/inputs.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

import pytest
import yaml

from protoneo.api.v1.runner import run_spec
from protoneo.cli import run_parser
from protoneo.llm import node_gate
from protoneo.store import Store

QWOPUS = "gpu/qwopus3.8-27b-flash-v2"
GEMMA = "gpu/gemma-4-26b-a4b-it"


def _lineup(home: Path, source: Path) -> None:
    data = yaml.safe_load(source.read_text())
    data["name"] = "gate-live"
    data["models"]["gemma"] = {
        "route": GEMMA, "node": "gpu", "family": "gemma", "context_window": 131072,
        "capabilities": {"tools": True, "json_schema": True}, "max_tokens": 8192,
    }  # fmt: skip
    data["roles"]["panel"]["gemma"] = "gemma"
    (home / "lineups").mkdir(parents=True)
    (home / "lineups" / "gate-live.yaml").write_text(yaml.safe_dump(data, sort_keys=False))


def _spec(path: Path) -> None:
    def seat(pid: str, role: str, caps: list[str]) -> dict[str, Any]:
        return {"participant_id": pid, "kind": "ai", "role": "assessor", "lineup_role": role,
                "persona": "You check whether the evaluation supports the claims.",
                "capabilities": caps}  # fmt: skip

    path.write_text(yaml.safe_dump({
        "app": "generic", "policy": "generic", "title": "Node gate live",
        "criteria": [{"criterion_id": "soundness", "title": "Soundness of the claims",
                      "description": "1 unsupported, 4 fully supported by the evidence.",
                      "scale": {"kind": "ordinal", "min": 1, "max": 4, "step": 1},
                      "decision_rule": "median"}],
        "participants": [
            seat("p_gemma", "panel.gemma", ["assess"]),
            seat("p_qwopus", "panel.technical", ["assess"]),
            seat("p_synth", "panel.technical", ["synthesize"]),
        ],
        "protocol": {"name": "sequence", "params": {"phases": [
            {"name": "independent"},
            {"name": "synthesize", "params": {"participant_id": "p_synth"}}]}},
        "budget": {"max_concurrency": 4}, "seed": 7,
    }))  # fmt: skip


async def test_two_models_on_gpu_load_once_each(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, live_inputs: Path
) -> None:
    if os.environ.get("PROTONEO_LINEUP") != "lab-mix":
        pytest.skip("needs PROTONEO_LINEUP=lab-mix")
    paper = live_inputs / "kestrel.pdf"
    if not paper.is_file():
        pytest.skip(f"no {paper}")
    real_home = live_inputs.parent
    home = tmp_path / "home"
    _lineup(home, real_home / "lineups" / "lab-mix.yaml")
    shutil.copy(paper, tmp_path / "kestrel.pdf")
    spec = tmp_path / "gate.yaml"
    _spec(spec)
    monkeypatch.setenv("PROTONEO_HOME", str(home))
    monkeypatch.delenv("PROTONEO_DB", raising=False)
    gates: list[node_gate.NodeGate] = []

    class Recorded(node_gate.NodeGate):
        def __init__(self, *a: Any, **kw: Any) -> None:
            super().__init__(*a, **kw)
            gates.append(self)

    monkeypatch.setattr("protoneo.runtime.context.NodeGate", Recorded)
    argv = [str(spec), "--lineup", "gate-live", "--source", str(tmp_path / "kestrel.pdf")]
    out = io.StringIO()
    started = time.monotonic()
    code = await run_spec(run_parser().parse_args(argv), out=out)
    took = time.monotonic() - started
    assert code == 0, out.getvalue()[-4000:]

    store = await Store.open(home / "data" / "protoneo.db")
    try:
        [run] = await store.runs.list()
        turns = await store.turns.list_for_run(run.run_id)
        events = await store.events.read_after(run.run_id)
    finally:
        await store.close()
    waits = [e.data for e in events if e.type == "turn_waiting"]
    [gate] = gates
    summary = {
        "run": run.status, "seconds": round(took, 1), "loads": gate.loads("gpu"),
        "swaps": gate.swaps("gpu"), "waits": waits,
        "turns": [(t.participant_id, t.status, t.model_served, t.latency_ms) for t in turns],
    }  # fmt: skip
    print(json.dumps(summary, indent=1))
    assert run.status == "completed"
    # Ingest describes figures on qwopus first; the panel step then loads each model once.
    loads = gate.loads("gpu")
    assert loads[-2:] == [GEMMA, QWOPUS] and set(loads[:-2]) <= {QWOPUS}
    assert gate.swaps("gpu") == len(loads) - 1
    assert {t.model_served for t in turns} == {GEMMA, QWOPUS}
    assert any(w["waiting"] for w in waits) and any(not w["waiting"] for w in waits)
