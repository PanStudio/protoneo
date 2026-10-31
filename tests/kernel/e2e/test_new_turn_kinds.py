"""GenericPolicy runs moderate, cross_examine and adjudicate turns end to end (S2.02)."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from protoneo.api.v1.runner import run_spec
from protoneo.cli import run_parser
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.sources.parsers import parse
from protoneo.store import Store

SOURCE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
VALUES = {"p_adopt": 1, "p_reject": 4}


def _ai(pid: str, caps: list[str], **tags: str) -> dict[str, Any]:
    return {
        "participant_id": pid, "kind": "ai", "role": pid, "lineup_role": "dev",
        "capabilities": caps, "tags": tags,
    }  # fmt: skip


SPEC = {
    "app": "generic",
    "policy": "generic",
    "title": "new turn kinds",
    "source_files": [str(SOURCE)],
    "criteria": [
        {
            "criterion_id": "soundness",
            "title": "Soundness",
            "scale": {"kind": "ordinal", "min": 1, "max": 4, "step": 1},
            "decision_rule": "chair",
        }
    ],  # fmt: skip
    "participants": [
        _ai("p_adopt", ["assess", "respond"], advocate="adopt"),
        _ai("p_reject", ["assess", "respond"], advocate="reject"),
        _ai("p_mod", ["moderate"]),
        _ai("p_judge", ["adjudicate"]),
    ],
    "protocol": {
        "name": "sequence",
        "params": {
            "phases": [
                {"name": "independent"},
                {
                    "name": "moderated_debate",
                    "params": {
                        "moderator": "p_mod",
                        "max_steps": 1,
                        "require_basis_for_change": False,
                    },
                },
                {"name": "cross_exam", "params": {"max_steps": 1}},
                {"name": "adversarial", "params": {"rounds": 1}},
            ]
        },
    },  # fmt: skip
    "seed": 3,
}


def _event(kind: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "local_id": "c1", "kind": kind, "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    return base | kw


def _prompt(req: LLMRequest) -> str:
    return req.messages[-1].content


def _agenda_events(text: str) -> list[tuple[str, str]]:
    """``(event_id, speaker label)`` for each event line of the AGENDA section."""
    section = text.split("AGENDA", 1)[1].split("ITEMS ADDRESSED TO YOU", 1)[0]
    return re.findall(r"^- (e\d+) \| (Panelist [A-Z]+|You)", section, flags=re.MULTILINE)


def respond(req: LLMRequest) -> dict[str, Any]:
    kind, pid, text = req.tags["kind"], req.tags["participant_id"], _prompt(req)
    if kind == "assess":
        claim = _event("claim", text=f"{pid} reads the evaluation.")
        stance = _event(
            "stance", local_id="c2", criterion_id="soundness", value=VALUES[pid],
            confidence=0.7, text="From the evaluation.", targets=["c1"],
        )  # fmt: skip
        return {"events": [claim, stance]}
    if kind == "moderate":
        label = re.search(r"proposed for (Panelist [A-Z]+)", text)
        assert label is not None, text
        agenda = [{"participant": label.group(1), "kind": "criterion", "ref": "soundness",
                   "note": "defend the rating"}]  # fmt: skip
        return {"events": [_event("note", text="One speaker.", ext={"outcome": None,
                                                                   "agenda": agenda})]}  # fmt: skip
    if kind == "cross_examine":
        [(target, label)] = _agenda_events(text)
        return {"events": [_event("challenge", targets=[target], addressed_to=[label],
                                  text="Where is the baseline?")]}  # fmt: skip
    if kind == "adjudicate" and "Rule on each" in text:
        # The soundness crux is on the agenda; the judge rules on the challenge behind it.
        disputed = re.findall(r"^(e\d+) \| [^|]+ \| challenge", text, flags=re.MULTILINE)
        assert disputed, text
        rulings = [_event("ruling", targets=[disputed[0]], text="The objection stands.",
                          ext={"outcome": "upheld"})]  # fmt: skip
        return {"events": rulings}
    if kind == "adjudicate":
        return {"events": [_event("decision", criterion_id="soundness", value=2,
                                  text="The middle reading holds.")]}  # fmt: skip
    answers = [
        _event("answer", local_id=f"a{i}", targets=[eid], text="See the evaluation.")
        for i, (eid, _) in enumerate(_agenda_events(text)) if "AGENDA" in text
    ]  # fmt: skip
    return {"events": answers or [_event("note", text="I keep my reading.")]}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("PROTONEO_LINEUP", "PROTONEO_DB"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    return tmp_path


async def test_moderate_cross_examine_and_adjudicate_turns_run(home: Path) -> None:
    spec_path = home / "spec.yaml"
    spec_path.write_text(yaml.safe_dump(SPEC))
    out = io.StringIO()
    args = run_parser().parse_args([str(spec_path), "--model", "scripted/dev"])
    assert await run_spec(args, llm=ScriptedLLM(default=respond), out=out, parse_fn=parse) == 0, (
        out.getvalue()
    )

    store = await Store.open(home / "data" / "protoneo.db")
    try:
        [run] = await store.runs.list()
        turns = await store.turns.list_for_run(run.run_id)
        steps = await store.steps.list_for_run(run.run_id)
        ledger = await store.ledger.read(run.run_id)
    finally:
        await store.close()
    assert run.status == "completed", out.getvalue()
    assert {t.status for t in turns} == {"accepted"}
    kinds = [t.kind for t in sorted(turns, key=lambda t: t.step_index)]
    for needed in ("moderate", "cross_examine", "adjudicate"):
        assert needed in kinds

    [note] = [e for e in ledger if e.speaker == "p_mod"]
    assert note.kind == "note" and note.ext["agenda"][0]["ref"] == "soundness"
    debate = next(s for s in steps if s.protocol_path.endswith("1:moderated_debate")
                  and s.plan[0]["kind"] == "respond")  # fmt: skip
    assert debate.plan[0]["rationale"] == f"agenda from moderator note {note.event_id}"

    assert any(e.kind == "challenge" for e in ledger)
    judged = [e.kind for e in ledger if e.speaker == "p_judge"]
    assert "ruling" in judged and judged[-1] == "decision"
    assert judged.index("ruling") < judged.index("decision")
    final = ledger[-1]
    assert (final.speaker, final.kind, final.value) == ("system", "decision", 2)
