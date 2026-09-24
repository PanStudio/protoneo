"""The review pipeline end to end on the synthetic paper, with ScriptedLLM and no network.

Ingest, casting from a synthetic lineup, sequence[independent, moderated_debate,
synthesize], kernel decisions, the author report and the metrics all run through
``apps.review.orchestrate`` exactly as the CLI drives them.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from apps.review.orchestrate import review_file
from apps.review.policy import ReviewPolicy
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import open_kernel
from protoneo.sources.parsers import parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
MERIT = {"p_technical": 2, "p_skeptic": 4}
_SPAN = re.compile(r"^⟦(s\d*:\d+)⟧ (.+)$", re.M)
_STANCE = re.compile(r"^(e\d+) \|[^|]*\| stance (\w+)=(\d)", re.M)


def _prompt(req: LLMRequest) -> str:
    return "\n".join(m.content for m in req.messages)


def _evidence(req: LLMRequest, pick: int) -> list[dict[str, str]]:
    spans = [(m, t) for m, t in _SPAN.findall(_prompt(req)) if len(t.split()) >= 12]
    marker, text = spans[pick % len(spans)]
    return [{"span": marker, "quote": " ".join(text.split()[:8])}]


def _assess(req: LLMRequest, pid: str) -> dict[str, Any]:
    scores = [
        {"criterion_id": c, "value": MERIT.get(pid, 3) if c == "overall_merit" else 3,
         "confidence": 0.7, "reason": f"{c} as read"}
        for c in ("overall_merit", "soundness", "novelty", "presentation")
    ]  # fmt: skip
    weakness = {"text": f"{pid} finds the evaluation thin.", "severity": "major",
                "fixability": "moderate", "section": "Evaluation",
                "evidence": _evidence(req, 3)}  # fmt: skip
    return {
        "summary": "A client-side checkpoint aggregation layer.",
        "strengths": [{"text": "The design is clear.", "evidence": _evidence(req, 1)}],
        "weaknesses": [weakness], "questions": [], "scores": scores,
    }  # fmt: skip


def _synthesize(req: LLMRequest) -> dict[str, Any]:
    by_crit: dict[str, list[tuple[str, int]]] = {}
    for event_id, crit, value in _STANCE.findall(_prompt(req)):
        by_crit.setdefault(crit, []).append((event_id, int(value)))
    cruxes = [
        {"text": f"The panel disagrees on {crit}.", "events": [e for e, _ in found],
         "status": "unresolved", "resolution": ""}
        for crit, found in by_crit.items()
        if len({v for _, v in found}) > 1
    ]  # fmt: skip
    first = next(iter(by_crit.values()))[0][0]
    return {
        "summary": "Useful design, thin evaluation.",
        "agreements": [{"text": "The design is clear.", "events": [first]}],
        "cruxes": cruxes,
        "revision_plan": [{"priority": 1, "action": "Report variance.", "events": [first]}],
    }


def respond(req: LLMRequest) -> dict[str, Any]:
    kind, pid = req.tags["kind"], req.tags["participant_id"]
    if kind == "assess":
        return _assess(req, pid)
    if kind == "respond":
        action = {"type": "claim", "targets": [], "addressed_to": [], "polarity": "weakness",
                  "text": "The scaling claim rests on simulation only.",
                  "evidence": _evidence(req, 5)}  # fmt: skip
        return {"actions": [action], "score_updates": []}
    if kind == "synthesize":
        return _synthesize(req)
    cites = [e | {"event": None} for e in _evidence(req, 2)]
    return {"body_md": "The panel was split on overall merit.", "citations": cites}


def _decision_table(markdown: str) -> dict[str, str]:
    section = markdown.split("## Decisions", 1)[1].split("\n## ", 1)[0]
    rows = [r for r in section.splitlines() if r.startswith("| ") and "---" not in r][1:]
    return {cells[0]: cells[1] for cells in (
        [c.strip() for c in r.strip("|").split("|")] for r in rows)}  # fmt: skip


@pytest.mark.asyncio
async def test_review_pipeline_end_to_end(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    llm = ScriptedLLM(default=respond)
    ctx = await open_kernel(
        policies={"review": ReviewPolicy()}, lineup="synthetic", home=lineup_home,
        db_path=lineup_home / "data" / "protoneo.db", llm=llm, parse_fn=parse,
    )  # fmt: skip
    try:
        result = await review_file(ctx, FIXTURE, program_id="adaptive_venue", seed=3)
        record = await ctx.runs.record(result.run_id)
    finally:
        await ctx.close()

    assert result.status == "completed", record.run.stop_reason
    decisions = record.decisions
    assert list(decisions) == [c.criterion_id for c in record.spec.criteria]
    assert all(ev.value is not None for ev in decisions.values())
    assert decisions["overall_merit"].ext["distribution"]["p_skeptic"] == 4

    assert result.report_path is not None
    assert result.report_status == "completed"
    table = _decision_table(result.report_path.read_text(encoding="utf-8"))
    for cid, ev in decisions.items():
        crit = record.spec.criterion(cid)
        label = crit.scale.label_for(ev.value)
        shown = f"{ev.value} ({label})" if label and label != str(ev.value) else str(ev.value)
        assert table[crit.title] == shown

    metrics = json.loads(result.metrics_path.read_text(encoding="utf-8"))
    assert metrics["citation_verification_rate"] == 1.0
    summary = result.summary
    assert summary.debate_steps >= 1
    assert summary.unresolved_cruxes == ["The panel disagrees on overall_merit."]
    assert summary.model_loads["dyn"] == ["dyn/fast-model", "dyn/big-model"]
    assert llm.count(kind="write") == 5
