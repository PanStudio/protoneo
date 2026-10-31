"""The decision app end to end on synthetic_adr.md with ScriptedLLM and no network.

sequence[independent, adversarial, vote] runs through ``apps.decision.orchestrate`` as the
CLI drives it. The cost assessor finds the appendix line that excludes cross-region
replication from Option B's $1,700, and the kernel verifies that quote against the source.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from apps.decision.manifest import manifest
from apps.decision.orchestrate import decide_file
from apps.decision.program import parse_options
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import open_kernel
from protoneo.sources.parsers import parse

ADR = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_adr.md"
HIDDEN = "it is not included in the $1,700 figure"
LATENCY = "delivery latency is under a second in the provider's published figures"

LINEUP = """
name: synthetic
thinking_off: {reasoning_effort: none, chat_template_kwargs: {enable_thinking: false}}
nodes: {n1: {resident_models: 3}}
models:
  a: {route: n1/a, node: n1, family: fa, context_window: 131072,
      capabilities: {tools: true, json_schema: true}}
  b: {route: n1/b, node: n1, family: fb, context_window: 131072,
      capabilities: {tools: true, json_schema: true}}
roles:
  panel: {technical: a, skeptic: a, novelty: b, clarity: b}
  judge: a
  report_writer: a
"""

# Assessor -> (choice, record_supports_decision) at assessment and at the vote.
ASSESS = {"p_technical": ("B", True), "p_cost": ("A", False), "p_operations": ("A", False)}
VOTE = {"p_technical": ("A", False), "p_cost": ("A", False), "p_operations": ("C", False)}


def _text(req: LLMRequest) -> str:
    return "\n".join(m.content for m in req.messages)


def _event(kind: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "local_id": "c1", "kind": kind, "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    return base | kw


def _cite(req: LLMRequest, quote: str) -> list[dict[str, Any]]:
    """A citation of ``quote`` on the span whose prompt block contains it."""
    for block in _text(req).split("\n\n"):
        if quote in block and block.startswith("⟦"):
            return [{"span_id": block.split(" ", 1)[0], "event_id": None, "quote": quote}]
    raise AssertionError(f"no span holds {quote!r}")


def _stances(table: dict[str, tuple[str, bool]], pid: str, start: int) -> list[dict[str, Any]]:
    choice, supported = table[pid]
    return [
        _event("stance", local_id=f"s{start}", criterion_id="choice", value=choice,
               confidence=0.7, text=f"{pid} weighs the full costs."),
        _event("stance", local_id=f"s{start + 1}", criterion_id="record_supports_decision",
               value=supported, confidence=0.7, text="Read against the appendix."),
    ]  # fmt: skip


class Panel:
    def __init__(self) -> None:
        self.rejected_stance = False

    def __call__(self, req: LLMRequest) -> dict[str, Any]:
        kind, pid, text = req.tags["kind"], req.tags["participant_id"], _text(req)
        if kind == "assess":
            claim = (
                _event("claim", text="Option B's $1,700 leaves out cross-region replication.",
                       tags=["cost"], citations=_cite(req, HIDDEN))
                if pid == "p_cost"
                else _event("claim", text="B meets the latency driver.", tags=["benefit"],
                            citations=_cite(req, LATENCY))
            )  # fmt: skip
            return {"events": [claim, *_stances(ASSESS, pid, 2)]}
        if kind == "respond":
            events = [_event("claim", text=f"{pid} argues its option.", tags=["benefit"],
                             citations=_cite(req, LATENCY))]  # fmt: skip
            if pid == "p_adv_b":
                if "advocates do not take stances" in text:
                    self.rejected_stance = True
                else:
                    events += _stances(ASSESS, "p_technical", 2)
            return {"events": events}
        if kind == "adjudicate" and "Rule on each" in text:
            found = re.search(r"^(e\d+) \|[^\n]*\| claim \|[^\n]*#cost", text, flags=re.M)
            assert found, text
            ruling = _event("ruling", targets=[found.group(1)], ext={"outcome": "upheld"},
                            text="The appendix excludes replication from B's figure.")
            return {"events": [ruling]}  # fmt: skip
        if kind == "adjudicate":
            return {"events": [_event("decision", criterion_id="choice", value="A",
                                      text="With replication counted, B is the dearest.")]}
        if kind == "vote":
            return {"events": _stances(VOTE, pid, 1)}
        return {"body_md": "Option B's cost leaves out replication.",
                "citations": [{"span": c["span_id"], "quote": HIDDEN, "event": None}
                              for c in _cite(req, HIDDEN)]}  # fmt: skip


@pytest.mark.asyncio
async def test_decision_surfaces_the_hidden_appendix_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "lineups").mkdir()
    (tmp_path / "lineups" / "synthetic.yaml").write_text(LINEUP, encoding="utf-8")
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    panel = Panel()
    ctx = await open_kernel(
        policies={}, manifests=[manifest], lineup="synthetic", home=tmp_path,
        db_path=tmp_path / "data" / "protoneo.db", llm=ScriptedLLM(default=panel),
        parse_fn=parse,
    )  # fmt: skip
    try:
        options = parse_options(["A=PostgreSQL table", "B=Managed log", "C=Self-hosted log"])
        result = await decide_file(ctx, ADR, options=options, seed=5)
    finally:
        await ctx.close()

    record = result.record
    assert result.status == "completed", result.stop_reason
    ledger = record.ledger

    [hidden] = [e for e in ledger.valid_claims() if "cost" in e.tags]
    assert hidden.speaker == "p_cost" and hidden.verification == "verified"
    assert hidden.citations[0].quote == HIDDEN and hidden.citations[0].status == "verified"
    assert ledger.is_trusted(hidden.event_id)

    advocates = {p.participant_id for p in record.spec.participants if "advocate" in p.tags}
    assert advocates == {"p_adv_a", "p_adv_b", "p_adv_c"}
    assert panel.rejected_stance
    assert not [e for e in ledger.events if e.kind == "stance" and e.speaker in advocates]

    judge = [e.kind for e in ledger.events if e.speaker == "p_judge"]
    assert judge == ["ruling", "decision"]
    decisions = {cid: ev.value for cid, ev in record.decisions.items()}
    assert decisions == {"choice": "A", "record_supports_decision": False}

    assert result.report_status == "completed" and result.report_path is not None
    body = result.report_path.read_text(encoding="utf-8")
    assert "Costs and risks the record understates" in body
