"""Live (D-43): two seats on two models of one single-resident node, over one paper.

The lineup is $PROTONEO_LINEUP plus a gemma model on the node that serves its
panel.technical (and vision) model, written to a temporary home with its own database. Seat one
runs gemma, seat two and the synthesizer run the technical model, so the node ends
the test on the model it had. The node gate must load each model once (one swap in
the step), never overlap them, and record its waits as turn_waiting events. Needs
PROTONEO_LINEUP naming a lineup under $PROTONEO_HOME/lineups whose technical model
sits on a single-resident node that also serves gemma-4-26b-a4b-it. The paper is
PROTONEO_LIVE_INPUT or the first PDF under $PROTONEO_HOME/inputs.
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


def _lineup(home: Path, source: Path) -> tuple[str, str, str]:
    """Write the gate lineup; return the node, its technical model route and the gemma route."""
    data = yaml.safe_load(source.read_text())
    technical = data["models"][data["roles"]["panel"]["technical"]]
    node, route = technical["node"], technical["route"]
    gemma = f"{route.split('/', 1)[0]}/gemma-4-26b-a4b-it"
    data["name"] = "gate-live"
    data["models"]["gemma"] = {
        "route": gemma, "node": node, "family": "gemma", "context_window": 131072,
        "capabilities": {"tools": True, "json_schema": True}, "max_tokens": 8192,
    }  # fmt: skip
    data["roles"]["panel"]["gemma"] = "gemma"
    (home / "lineups").mkdir(parents=True)
    (home / "lineups" / "gate-live.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    return node, route, gemma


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
            seat("p_technical", "panel.technical", ["assess"]),
            seat("p_synth", "panel.technical", ["synthesize"]),
        ],
        "protocol": {"name": "sequence", "params": {"phases": [
            {"name": "independent"},
            {"name": "synthesize", "params": {"participant_id": "p_synth"}}]}},
        "budget": {"max_concurrency": 4}, "seed": 7,
    }))  # fmt: skip


async def test_two_models_on_one_node_load_once_each(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, live_inputs: Path
) -> None:
    source = live_inputs.parent / "lineups" / f"{os.environ.get('PROTONEO_LINEUP', '')}.yaml"
    if not source.is_file():
        pytest.skip(f"needs PROTONEO_LINEUP naming a lineup at {source}")
    chosen = os.environ.get("PROTONEO_LIVE_INPUT")
    pdfs = [Path(chosen).expanduser()] if chosen else sorted(live_inputs.glob("*.pdf"))
    if not pdfs or not pdfs[0].is_file():
        pytest.skip(f"set PROTONEO_LIVE_INPUT or put a PDF in {live_inputs}")
    paper = pdfs[0]
    home = tmp_path / "home"
    node, technical, gemma = _lineup(home, source)
    shutil.copy(paper, tmp_path / "paper.pdf")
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
    argv = [str(spec), "--lineup", "gate-live", "--source", str(tmp_path / "paper.pdf")]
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
        "run": run.status, "seconds": round(took, 1), "loads": gate.loads(node),
        "swaps": gate.swaps(node), "waits": waits,
        "turns": [(t.participant_id, t.status, t.model_served, t.latency_ms) for t in turns],
    }  # fmt: skip
    print(json.dumps(summary, indent=1))
    assert run.status == "completed"
    # Ingest describes figures on the technical model; the panel step then loads each model once.
    loads = gate.loads(node)
    assert loads[-2:] == [gemma, technical] and set(loads[:-2]) <= {technical}
    assert gate.swaps(node) == len(loads) - 1
    assert {t.model_served for t in turns} == {gemma, technical}
    assert any(w["waiting"] for w in waits) and any(not w["waiting"] for w in waits)
