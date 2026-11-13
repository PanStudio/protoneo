"""Interview probe (§10.1): as-of views, answer-only output, decisions never change."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from protoneo.core.errors import Conflict
from protoneo.core.scale import Scale
from protoneo.core.spec import Criterion, ParticipantSpec, ProtocolSpec, RunSpec, Span
from protoneo.core.turns import TurnRequest
from protoneo.ledger.types import LedgerEventDraft
from protoneo.ledger.views import LedgerView
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.policy.generic import GenericPolicy
from protoneo.probes.interview import InterviewProbe
from protoneo.protocols.aggregate import aggregate_decisions
from protoneo.protocols.registry import default_registry
from protoneo.runtime.events import EventService
from protoneo.runtime.loop import load_run_state
from protoneo.runtime.record import load_record
from protoneo.runtime.service import RunService
from protoneo.runtime.tokens import TokenHub
from protoneo.sources.parsers import parse
from protoneo.sources.service import SourceService
from protoneo.store import EventRow, Store
from protoneo.tools.registry import default_tool_registry

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_proposal.md"
QUOTE = "Two of the three districts, Asheru and Kobbe Valley, have no reliable cellular coverage"
VALUES = {"p_a": 1, "p_b": 3, "p_c": 4}


def _event(kind: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "local_id": "c1", "kind": kind, "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    return base | kw


@dataclass
class Env:
    store: Store
    sources: SourceService
    llm: ScriptedLLM
    probe: InterviewProbe
    run_id: str
    spans: list[Span]
    published: list[EventRow]

    async def close(self) -> None:
        await self.sources.close()
        await self.store.close()


def _responder(spans: list[Span], interview: dict[str, Any]) -> Any:
    span = next(s for s in spans if QUOTE in s.text)
    cite = [{"span_id": f"s:{span.seq}", "event_id": None, "quote": QUOTE}]

    def respond(req: LLMRequest) -> dict[str, Any]:
        kind = req.tags["kind"]
        if kind == "interview":
            return interview
        if kind == "synthesize":
            return {"events": [_event("note", text="The panel is split on feasibility.")]}
        pid = req.tags["participant_id"]
        claim = _event("claim", text="Coverage is missing.", citations=cite)
        stance = _event("stance", local_id="c2", criterion_id="q1", value=VALUES[pid],
                        confidence=0.7, targets=["c1"], text="ok")  # fmt: skip
        return {"events": [claim, stance]}

    return respond


def answer_reply(spans: list[Span]) -> dict[str, Any]:
    span = next(s for s in spans if QUOTE in s.text)
    cite = [{"span_id": f"s:{span.seq}", "event_id": None, "quote": QUOTE}]
    return {"events": [_event("answer", text="Coverage gaps sink feasibility.", citations=cite)]}


def spec(source_id: str) -> RunSpec:
    panel = [
        ParticipantSpec(
            participant_id=p, kind="ai", role="member", model="local/m", capabilities={"assess"}
        )
        for p in VALUES
    ]
    synth = ParticipantSpec(
        participant_id="p_syn", kind="ai", role="chair", model="local/s",
        capabilities={"synthesize"},
    )  # fmt: skip
    return RunSpec(
        app="generic", sources=[source_id],
        criteria=[Criterion(criterion_id="q1", title="Feasibility",
                            scale=Scale(kind="ordinal", min=1, max=4, step=1))],
        participants=[*panel, synth],
        protocol=ProtocolSpec(
            name="sequence", params={"phases": [{"name": "independent"}, {"name": "synthesize"}]}
        ),
        policy="generic",
    )  # fmt: skip


async def open_env(tmp: Path, interview: dict[str, Any] | None = None, **policies: Any) -> Env:
    store = await Store.open(tmp / "protoneo.db")
    sources = SourceService(store, parse_fn=parse)
    source_id = (await sources.ingest_file(FIXTURE)).source_id
    spans = await sources.spans(source_id)

    async def spans_for(ids: list[str]) -> list[Span]:
        return [s for i in ids for s in await sources.spans(i)]

    llm = ScriptedLLM(default=_responder(spans, interview or answer_reply(spans)))
    events, tools = EventService(store), default_tool_registry()
    svc = RunService(
        store, llm=llm, policies={"generic": GenericPolicy()}, protocols=default_registry(),
        tools=tools, events=events, tokens=TokenHub(), spans_for=spans_for,
    )  # fmt: skip
    run = await svc.create(spec(source_id), app="generic")
    assert (await svc.run_until_done(run.run_id)).status == "completed"
    await svc.close()
    published: list[EventRow] = []
    events.add_listener(published.append)
    table = policies or {"generic": GenericPolicy()}
    probe = InterviewProbe(store, llm, tools, table, spans_for, events=events)
    return Env(store, sources, llm, probe, run.run_id, spans, published)


@pytest.fixture
async def env(tmp_path: Path) -> AsyncIterator[Env]:
    e = await open_env(tmp_path)
    yield e
    await e.close()


def _ledger_section(req: LLMRequest) -> str:
    user = req.messages[1].content
    assert isinstance(user, str)
    return user.split("=== LEDGER ===")[1].split("=== ")[0]


async def test_interview_as_of_early_seq_does_not_see_later_events(env: Env) -> None:
    tip = await env.store.ledger.max_seq(env.run_id)
    assert tip == 8  # three claims, three stances, a note, a decision
    ans = await env.probe.interview(
        env.run_id, "p_a", "Why this value?", as_of_seq=3, visibility="anonymized"
    )

    assert ans.status == "accepted"
    ledger = _ledger_section(env.llm.calls_matching(kind="interview")[-1])
    lines = [ln.split(" | ")[0] for ln in ledger.strip().splitlines()[1:]]
    assert lines == ["e1", "e2", "e3", "e9"]
    assert "Why this value?" in ledger
    turn = await env.store.turns.get(env.run_id, ans.turn_id)
    assert turn is not None and turn.phase == "probe" and turn.step_index is None
    assert turn.prompt_artifact is not None
    prompt = json.loads(await env.store.artifacts.get_text(turn.prompt_artifact))[1]["content"]
    assert all(f"e{later} |" not in prompt for later in range(4, tip + 1))

    rows = await env.store.ledger.read(env.run_id, after_seq=tip)
    assert [(r.kind, r.speaker) for r in rows] == [("question", "probe:user"), ("answer", "p_a")]
    assert rows[1].targets == [rows[0].event_id] and rows[0].addressed_to == ["p_a"]
    assert ans.verification == "verified" and ans.citations[0].status == "verified"
    assert [e.type for e in env.published] == ["turn_accepted", "ledger_appended"]
    assert env.published[0].data["asker"]["kind"] == "human"


async def test_interview_defaults_to_the_visibility_the_participant_had(env: Env) -> None:
    await env.probe.interview(env.run_id, "p_a", "Why?")  # last turn was a blind assess
    ledger = _ledger_section(env.llm.calls_matching(kind="interview")[-1])
    speakers = {ln.split(" | ")[1] for ln in ledger.strip().splitlines()[1:]}
    assert speakers == {"You"}


async def test_interview_stance_is_rejected_by_contract(tmp_path: Path) -> None:
    stance = _event("stance", criterion_id="q1", value=4, confidence=0.9, text="Now 4.")
    e = await open_env(tmp_path, {"events": [stance]})
    before = await e.store.ledger.max_seq(e.run_id)
    ans = await e.probe.interview(e.run_id, "p_a", "Would you raise it?")
    assert ans.status == "failed" and ans.attempts == 3
    assert any("stance" in v for v in ans.violations)
    assert await e.store.ledger.max_seq(e.run_id) == before
    assert [ev.type for ev in e.published] == ["turn_failed"]
    with pytest.raises(Conflict):
        await e.probe.check(e.run_id, "p_a", "Would you raise it?")
    await e.probe.check(e.run_id, "p_a", "Would you raise it now?")
    await e.close()


class StanceSmuggler(GenericPolicy):
    """A policy that lets a stance through, so only the kernel checks stand in the way."""

    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        cite = output["events"][0]["citations"]
        return [
            LedgerEventDraft(local_id="a1", kind="answer", text="Because.", citations=cite),
            LedgerEventDraft(local_id="s1", kind="stance", criterion_id="q1", value=4),
        ]


async def test_interview_stance_is_rejected_by_kernel_validation(tmp_path: Path) -> None:
    e = await open_env(tmp_path, generic=StanceSmuggler())
    before = await e.store.ledger.max_seq(e.run_id)
    ans = await e.probe.interview(e.run_id, "p_b", "Would you raise it?")
    assert ans.status == "failed"
    assert any("kind 'stance' is not allowed in a interview turn" in v for v in ans.violations)
    assert await e.store.ledger.max_seq(e.run_id) == before
    await e.close()


async def test_decisions_unchanged_after_any_number_of_interviews(env: Env) -> None:
    before = await load_record(env.store, env.run_id)
    state_before = await load_run_state(env.store, env.run_id)
    asks = [("p_a", None), ("p_b", 3), ("p_c", None), ("p_syn", None), ("p_a", 1)]
    for pid, as_of in asks:
        ans = await env.probe.interview(env.run_id, pid, f"Why, {pid}?", as_of_seq=as_of)
        assert ans.status == "accepted"
    after = await load_record(env.store, env.run_id)
    state_after = await load_run_state(env.store, env.run_id)

    assert after.decisions == before.decisions
    assert after.metrics == before.metrics  # interviews stay out of deliberation metrics
    crit = after.spec.criteria
    assert aggregate_decisions(after.ledger, crit) == aggregate_decisions(before.ledger, crit)
    assert state_after.steps == state_before.steps
    assert state_after.next_step_index == state_before.next_step_index
    for pid in [p.participant_id for p in after.spec.participants]:
        assert after.ledger.open_items(pid) == []
    added = after.ledger.events[before.ledger.seq :]
    assert len(added) == 2 * len(asks)
    assert {ev.kind for ev in added} == {"question", "answer"}
    later = env.llm.calls_matching(kind="interview")[-1]
    assert "Why, p_c?" not in _ledger_section(later)  # interviews never see each other
