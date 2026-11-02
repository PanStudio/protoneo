"""Human turns (§8.5): pause, structured and free-text answers, skip_after, interventions."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from protoneo.core.clock import fixed_clock
from protoneo.core.errors import ValidationFailed
from protoneo.core.spec import ParticipantSpec, ProtocolSpec, RunSpec
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.loop import load_run_state

HUMAN = ParticipantSpec(participant_id="p_h", kind="human", role="member", capabilities={"assess"})
CLERK = ParticipantSpec(
    participant_id="p_clerk", kind="ai", role="clerk", model="local/c", capabilities={"clerk"}
)


def _stance(value: Any, **kw: Any) -> dict[str, Any]:
    return {
        "local_id": "h1", "kind": "stance", "targets": [], "addressed_to": [],
        "criterion_id": "q1", "text": "My view.", "value": value, "confidence": 0.6,
        "citations": [], "tags": [], "ext": {"outcome": None}, **kw,
    }  # fmt: skip


def _spec(kit: Any, source_id: str, **params: Any) -> RunSpec:
    base = kit.spec(ProtocolSpec(name="independent", params=params))
    people = [p for p in base.participants if p.participant_id in ("p_a", "p_b")]
    return kit.with_source(
        base.model_copy(update={"participants": [*people, HUMAN, CLERK]}), source_id
    )


def _clerk_reply(req: LLMRequest) -> dict[str, Any]:
    if req.tags.get("participant_id") != "p_clerk":
        return {"events": [_stance({"p_a": 2, "p_b": 3}[req.tags["participant_id"]])]}
    marker = re.search(r"⟦s:(\d+)⟧ I rate feasibility 2", req.messages[1].content)
    assert marker, "the transcript must be the clerk's source"
    cite = {"span_id": f"s:{marker[1]}", "event_id": None, "quote": "I rate feasibility 2"}
    return {"events": [_stance(2, citations=[cite])]}


async def _human_turn(h: Any, run_id: str) -> str:
    turns = await h.store.turns.list_for_run(run_id)
    return next(t.turn_id for t in turns if t.participant_id == "p_h")


async def test_human_turn_pauses_rejects_invalid_and_resumes(kit: Any, tmp_path: Path) -> None:
    h = await kit.open(tmp_path / "db.sqlite", kit.scripted())
    run = await h.svc.create(_spec(kit, h.source_id), app="generic")
    assert (await h.svc.run_until_done(run.run_id)).status == "awaiting_human"
    turn_id = await _human_turn(h, run.run_id)
    assert (await h.store.turns.get(run.run_id, turn_id)).status == "awaiting_human"

    with pytest.raises(ValidationFailed) as err:
        await h.svc.respond_human(run.run_id, turn_id, {"output": {"events": [_stance(9)]}})
    assert err.value.errors and any("q1" in e or "scale" in e for e in err.value.errors)
    assert (await h.store.turns.get(run.run_id, turn_id)).status == "awaiting_human"

    await h.svc.respond_human(run.run_id, turn_id, {"output": {"events": [_stance(3)]}})
    final = await h.svc.run_until_done(run.run_id)
    assert final.status == "completed", final.stop_reason
    state = await load_run_state(h.store, run.run_id)
    assert state.ledger.current_stances("q1")["p_h"].value == 3
    await h.close()


async def test_free_text_answer_is_clerked_with_transcript_citations(
    kit: Any, tmp_path: Path
) -> None:
    h = await kit.open(tmp_path / "db.sqlite", ScriptedLLM(default=_clerk_reply))
    run = await h.svc.create(_spec(kit, h.source_id), app="generic")
    await h.svc.run_until_done(run.run_id)
    turn_id = await _human_turn(h, run.run_id)
    text = "I rate feasibility 2. The budget leaves out the hardware."
    await h.svc.respond_human(run.run_id, turn_id, {"text": text})
    assert (await h.svc.run_until_done(run.run_id)).status == "completed"

    state = await load_run_state(h.store, run.run_id)
    mine = [e for e in state.ledger.events if e.speaker == "p_h"]
    assert [e.kind for e in mine] == ["stance"] and mine[0].verification == "verified"
    source = await h.sources.get(mine[0].citations[0].span_id.split(":")[0])
    assert source.kind == "transcript"
    await h.close()


async def test_skip_after_proceeds_after_the_timeout(kit: Any, tmp_path: Path) -> None:
    with fixed_clock() as clock:
        h = await kit.open(tmp_path / "db.sqlite", kit.scripted())
        spec = _spec(kit, h.source_id, human_wait="skip_after", human_timeout_s=60, quorum=2)
        run = await h.svc.create(spec, app="generic")
        assert (await h.svc.run_until_done(run.run_id)).status == "awaiting_human"
        clock.advance(timedelta(seconds=30))
        assert (await h.svc.run_until_done(run.run_id)).status == "awaiting_human"
        clock.advance(timedelta(seconds=31))
        final = await h.svc.run_until_done(run.run_id)
        assert final.status == "completed", final.stop_reason
        turn = await h.store.turns.get(run.run_id, await _human_turn(h, run.run_id))
        assert turn.status == "skipped"
        await h.close()


async def test_intervention_challenge_is_an_open_item_for_its_addressee(
    kit: Any, tmp_path: Path
) -> None:
    gated = kit.Gated(kit.scripted(), block=lambda r: r.tags["kind"] == "synthesize")
    h = await kit.open(tmp_path / "db.sqlite", gated)
    chair = ParticipantSpec(
        participant_id="p_chair", kind="human", role="chair", capabilities={"moderate"}
    )
    base = kit.with_source(kit.spec(kit.SEQUENCE), h.source_id)
    spec = base.model_copy(update={"participants": [*base.participants, chair]})
    run = await h.svc.create(spec, app="generic")
    await h.svc.start(run.run_id)
    await kit.until(lambda: gated.waiting == 1)
    state = await load_run_state(h.store, run.run_id)
    target = state.ledger.current_stances("q1")["p_a"].event_id

    class Body:
        text, kind, targets, addressed_to, citations, participant_id = (
            "Why a 2? The schedule section supports more.",
            "challenge",
            [target],
            ["p_a"],
            [],
            None,
        )

    event = await h.svc.intervene(run.run_id, Body())
    state = await load_run_state(h.store, run.run_id)
    assert event.speaker == "p_chair"
    assert event.event_id in [e.event_id for e in state.ledger.open_items("p_a")]
    gated.gate.set()
    assert (await h.svc.run_until_done(run.run_id)).status == "completed"
    await h.close()
