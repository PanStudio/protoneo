"""``protoneo run examples/specs/generic_debate.yaml``: the kernel runs a spec with no app."""

from __future__ import annotations

import asyncio
import io
import random
from pathlib import Path
from typing import Any

import pytest
import yaml

from protoneo.api.v1.runner import run_spec
from protoneo.cli import run_parser
from protoneo.llm.cache import export_cassette
from protoneo.llm.node_gate import NodeGate, NodeSlot
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.sources.parsers import parse
from protoneo.store import Store
from tests.conftest import offline_llm

SPEC = Path(__file__).parents[3] / "examples" / "specs" / "generic_debate.yaml"
VALUES = {"p_methods": 2, "p_evidence": 3, "p_clarity": 3, "p_extra1": 2, "p_extra2": 3}
QUOTE = "improves checkpoint write throughput by 3.1x over direct writes"


def _event(kind: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "local_id": "c1", "kind": kind, "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    return base | kw


def _marker(req: LLMRequest) -> str | None:
    """The span marker (such as ``⟦s:4⟧``) the prompt puts before the quoted text."""
    for message in req.messages:
        for block in message.content.split("\n\n"):
            if QUOTE in block:
                return block.split(" ", 1)[0]
    return None


def respond(req: LLMRequest) -> dict[str, Any]:
    pid = req.tags["participant_id"]
    if req.tags["kind"] == "synthesize":
        return {"events": [_event("note", text="Two assessors rate soundness 3, one rates 2.")]}
    claim = _event(
        "claim", local_id="c1", text="The headline speedup is stated.",
        citations=[{"span_id": _marker(req), "event_id": None, "quote": QUOTE}],
    )  # fmt: skip
    stance = _event(
        "stance", local_id="c2", criterion_id="soundness", value=VALUES[pid], confidence=0.6,
        text="Rated from the evaluation section.", targets=["c1"],
    )  # fmt: skip
    return {"events": [claim, stance]}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("PROTONEO_LINEUP", "PROTONEO_DB"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    return tmp_path


async def test_generic_debate_spec_runs_to_completion(home: Path) -> None:
    llm = ScriptedLLM(default=respond)
    out = io.StringIO()
    args = run_parser().parse_args([str(SPEC), "--model", "scripted/dev"])
    assert await run_spec(args, llm=llm, out=out, parse_fn=parse) == 0, out.getvalue()

    lines = out.getvalue().splitlines()
    printed = [line.split()[1] for line in lines if line[:5].strip().isdigit()]
    assert printed[0] == "run_created" and printed[-1] == "run_completed"
    # Four turns commit their events, then the kernel commits the closing decision.
    assert printed.count("turn_accepted") == 4 and printed.count("ledger_appended") == 5
    assert any(line.startswith("  decision soundness = 3 ") for line in lines)

    store = await Store.open(home / "data" / "protoneo.db")
    try:
        [run] = await store.runs.list()
        turns = await store.turns.list_for_run(run.run_id)
        ledger = await store.ledger.read(run.run_id)
    finally:
        await store.close()
    assert run.status == "completed" and run.app == "generic"
    assert sorted(t.participant_id for t in turns if t.status == "accepted") == [
        "p_clarity", "p_evidence", "p_methods", "p_synth",
    ]  # fmt: skip
    kinds = [e.kind for e in ledger]
    assert kinds.count("claim") == 3 and kinds.count("stance") == 3
    assert kinds[-1] == "decision" and ledger[-1].value == 3
    assert {e.verification for e in ledger if e.kind == "claim"} == {"verified"}


async def test_a_failed_seat_turn_is_retried_and_the_run_completes(home: Path) -> None:
    # job_ab68ebdf: one seat spent every attempt and the 5-seat run died on quorum.
    cut = Rule(tags={"participant_id": "p_methods"}, content='{"events": [', times=3,
               finish_reason="length")  # fmt: skip
    llm = ScriptedLLM([cut], default=respond)
    out = io.StringIO()
    args = run_parser().parse_args([str(SPEC), "--model", "scripted/dev"])
    assert await run_spec(args, llm=llm, out=out, parse_fn=parse) == 0, out.getvalue()

    store = await Store.open(home / "data" / "protoneo.db")
    try:
        [run] = await store.runs.list()
        turns = await store.turns.list_for_run(run.run_id)
    finally:
        await store.close()
    assert run.status == "completed"
    methods = [(t.step_index, t.status) for t in turns if t.participant_id == "p_methods"]
    assert methods == [(0, "failed"), (1, "accepted")]
    assert llm.count(participant_id="p_evidence") == 1


async def test_lineup_roles_need_a_lineup_or_a_model(home: Path) -> None:
    out = io.StringIO()
    args = run_parser().parse_args([str(SPEC)])
    assert await run_spec(args, llm=ScriptedLLM(default=respond), out=out, parse_fn=parse) == 1
    assert "names lineup role 'dev' but no lineup is active" in out.getvalue()


async def test_a_missing_lineup_is_reported_not_raised(home: Path) -> None:
    out = io.StringIO()
    args = run_parser().parse_args([str(SPEC), "--lineup", "absent"])
    assert await run_spec(args, llm=ScriptedLLM(default=respond), out=out, parse_fn=parse) == 1
    assert "no lineup file at" in out.getvalue()


async def _turn_outputs(home: Path) -> tuple[str, list[tuple[str, Any]]]:
    store = await Store.open(home / "data" / "protoneo.db")
    try:
        [run] = await store.runs.list()
        turns = await store.turns.list_for_run(run.run_id)
    finally:
        await store.close()
    return run.run_id, sorted((t.participant_id, t.output) for t in turns)


async def test_capture_exports_a_cassette_that_replays_strictly(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_LLM_CACHE", "capture")
    llm = ScriptedLLM(default=respond)
    args = run_parser().parse_args([str(SPEC), "--model", "scripted/dev"])
    assert await run_spec(args, llm=llm, out=io.StringIO(), parse_fn=parse) == 0
    run_id, captured = await _turn_outputs(home)
    store = await Store.open(home / "data" / "protoneo.db")
    try:
        cassette = tmp_path / "cassette.jsonl"
        assert await export_cassette(store, cassette, run_id=run_id) == len(llm.calls)
    finally:
        await store.close()

    replay_home = tmp_path / "replay"
    monkeypatch.setenv("PROTONEO_HOME", str(replay_home))
    argv = [str(SPEC), "--model", "scripted/dev", "--replay", str(cassette)]
    out = io.StringIO()
    replay_args = run_parser().parse_args(argv)
    assert await run_spec(replay_args, llm=offline_llm(), out=out, parse_fn=parse) == 0, (
        out.getvalue()
    )
    assert (await _turn_outputs(replay_home))[1] == captured


class _Jitter:
    """ScriptedLLM with a random delay per call, so completion order differs from plan order."""

    def __init__(self, inner: ScriptedLLM, seed: int) -> None:
        self.inner, self.rng = inner, random.Random(seed)

    def capabilities(self, model: str) -> Any:
        return self.inner.capabilities(model)

    async def generate(self, req: LLMRequest, *, on_token: Any = None) -> Any:
        await asyncio.sleep(self.rng.uniform(0, 0.02))
        return await self.inner.generate(req, on_token=on_token)


async def test_gated_run_swaps_once_and_replays_exactly(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # D-43: two models on one single-resident node. The gate reorders calls, never results.
    raw = yaml.safe_load(SPEC.read_text())
    raw["source_files"] = [str((SPEC.parent / f).resolve()) for f in raw["source_files"]]
    routes = {"p_methods": "node/a", "p_evidence": "node/b", "p_clarity": "node/a",
              "p_synth": "node/b"}  # fmt: skip
    for p in raw["participants"]:
        p.pop("lineup_role")
        p["model"] = routes[p["participant_id"]]
    spec = tmp_path / "gated.yaml"
    spec.write_text(yaml.safe_dump(raw))
    monkeypatch.setenv("PROTONEO_LLM_CACHE", "capture")
    slots = {r: NodeSlot("node", 1) for r in routes.values()}
    gate = NodeGate(_Jitter(ScriptedLLM(default=respond), seed=3), slots)
    out = io.StringIO()
    assert await run_spec(run_parser().parse_args([str(spec)]), llm=gate, out=out,
                          parse_fn=parse) == 0, out.getvalue()  # fmt: skip
    assert gate.loads("node") == ["node/a", "node/b"] and gate.swaps("node") == 1
    run_id, captured = await _turn_outputs(home)
    store = await Store.open(home / "data" / "protoneo.db")
    try:
        cassette = tmp_path / "cassette.jsonl"
        await export_cassette(store, cassette, run_id=run_id)
    finally:
        await store.close()

    replay_home = tmp_path / "replay"
    monkeypatch.setenv("PROTONEO_HOME", str(replay_home))
    args = run_parser().parse_args([str(spec), "--replay", str(cassette)])
    assert await run_spec(args, llm=offline_llm(), out=io.StringIO(), parse_fn=parse) == 0
    assert (await _turn_outputs(replay_home))[1] == captured


@pytest.mark.parametrize("seed", range(6))
async def test_more_seats_than_slots_load_each_model_once(
    home: Path, tmp_path: Path, seed: int
) -> None:
    # D-43: five seats over two models with four slots. Slots go out grouped by model,
    # so the node loads each model once even though one seat waits for a slot.
    raw = yaml.safe_load(SPEC.read_text())
    raw["source_files"] = [str((SPEC.parent / f).resolve()) for f in raw["source_files"]]
    seat = next(p for p in raw["participants"] if p["participant_id"] == "p_methods")
    raw["participants"][3:3] = [
        {**seat, "participant_id": pid} for pid in ("p_extra1", "p_extra2")
    ]
    routes = ["node/a", "node/b", "node/a", "node/b", "node/a", "node/b"]
    for p, route in zip(raw["participants"], routes, strict=True):
        p.pop("lineup_role")
        p["model"] = route
    raw["budget"] = {"max_concurrency": 4}
    spec = tmp_path / "five.yaml"
    spec.write_text(yaml.safe_dump(raw))
    gate = NodeGate(_Jitter(ScriptedLLM(default=respond), seed=seed),
                    {r: NodeSlot("node", 1) for r in set(routes)})  # fmt: skip
    out = io.StringIO()
    assert await run_spec(run_parser().parse_args([str(spec)]), llm=gate, out=out,
                          parse_fn=parse) == 0, out.getvalue()  # fmt: skip
    assert gate.loads("node") == ["node/a", "node/b"] and gate.swaps("node") == 1
