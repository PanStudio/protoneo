"""``protoneo run examples/specs/generic_debate.yaml``: the kernel runs a spec with no app."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest

from protoneo.api.v1.runner import run_spec
from protoneo.cli import run_parser
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.sources.parsers import parse
from protoneo.store import Store

SPEC = Path(__file__).parents[3] / "examples" / "specs" / "generic_debate.yaml"
VALUES = {"p_methods": 2, "p_evidence": 3, "p_clarity": 3}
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


async def test_lineup_roles_need_a_lineup_or_a_model(home: Path) -> None:
    out = io.StringIO()
    args = run_parser().parse_args([str(SPEC)])
    assert await run_spec(args, llm=ScriptedLLM(default=respond), out=out, parse_fn=parse) == 1
    assert "names lineup role 'dev' but no lineup is active" in out.getvalue()
