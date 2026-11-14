"""TurnExecutor scenarios on ScriptedLLM: accept, retry, fail, tools, citations, labels (§8.2)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any, ClassVar

import pytest

from protoneo.core.spec import Span
from protoneo.core.turns import TurnRequest
from protoneo.ledger.views import LedgerView
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.llm.types import LLMRequest, ModelInfo, ToolCall
from protoneo.participants import TurnContext, TurnExecutor
from protoneo.participants.executor import parse_output
from protoneo.policy import GenericPolicy
from protoneo.policy.base import Strictness
from protoneo.sources.parsers import parse
from protoneo.sources.segment import row_to_span
from protoneo.sources.service import SourceService
from protoneo.store import Store

Ctx = Callable[..., TurnContext]
GOOD_QUOTE = "store checkpoints every ten minutes"


def event(local_id: str, kind: str, **kw: Any) -> dict[str, Any]:
    """One GenericPolicy output event with every field set."""
    base: dict[str, Any] = {
        "local_id": local_id, "kind": kind, "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    base.update(kw)
    return base


def cite(ref: str, quote: str) -> dict[str, Any]:
    return {"span_id": ref, "event_id": None, "quote": quote}


def answer(quote: str = GOOD_QUOTE, ref: str = "s:1") -> dict[str, Any]:
    return {
        "events": [
            event("c1", "claim", text="Checkpoints are frequent.", citations=[cite(ref, quote)]),
            event("s1", "stance", targets=["c1"], criterion_id="q1", value=3, confidence=0.7),
        ]
    }


def on_attempt(n: int, content: str | dict[str, Any]) -> Rule:
    return Rule(tags={"attempt": str(n)}, content=content)


def user_text(req: LLMRequest) -> str:
    return next(m.content for m in req.messages if m.role == "user")


async def test_accepted_first_try(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    tokens: list[str] = []
    scripted_llm.add(Rule(content=answer(), chunks=3))
    out = await TurnExecutor(scripted_llm).execute(turn_request, make_ctx(on_token=tokens.append))

    assert out.status == "accepted" and out.attempts == 1 and out.error is None
    assert "".join(tokens) == json.dumps(answer(), sort_keys=True)
    claim, stance = out.events
    assert claim.verification == "verified" and claim.speaker == "p_a"
    assert claim.citations[0].span_id == "sp_1" and claim.citations[0].status == "verified"
    assert stance.verification == "not_applicable" and stance.turn_id == "t_1"

    (call,) = scripted_llm.calls
    assert call.response_format is not None and call.response_format.name == "assess_output"
    assert call.tools == [] and call.seed is not None
    assert call.tags["participant_id"] == "p_a" and call.tags["turn_id"] == "t_1"
    assert out.usage["total_tokens"] > 0 and out.model_served == out.model_requested
    assert json.loads(out.prompt)[0]["role"] == "system"
    assert [e["type"] for e in json.loads(out.transcript)] == ["source", "llm_call", "attempt"]

    rows = out.to_ledger_rows(start_seq=3, run_id="r1")
    assert [r.event_id for r in rows] == ["e3", "e4"]
    assert rows[1].targets == ["e3"] and rows[0].turn_id == "t_1"
    assert rows[0].citations[0]["span_id"] == "sp_1"


async def test_invalid_json_is_retried(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    fenced = "```json\n" + json.dumps(answer()) + "\n```"
    scripted_llm.add(on_attempt(1, "I think the method is sound."), on_attempt(2, fenced))
    out = await TurnExecutor(scripted_llm).execute(turn_request, make_ctx())

    assert out.status == "accepted" and out.attempts == 2 and out.violations == []
    retry = user_text(scripted_llm.calls[1])
    assert "Your reply was not valid JSON" in retry
    assert "I think the method is sound" not in retry


async def test_contract_violation_retry_excludes_bad_output(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    bad = {
        "events": [
            event("s1", "stance", criterion_id="q1", value=9, text="BAD-OUTPUT-MARKER"),
        ]
    }
    scripted_llm.add(on_attempt(1, bad), on_attempt(2, answer()))
    out = await TurnExecutor(scripted_llm).execute(turn_request, make_ctx())

    assert out.status == "accepted" and out.attempts == 2
    first, second = scripted_llm.calls
    retry = user_text(second)
    assert retry.startswith(user_text(first))
    assert "PREVIOUS ATTEMPT WAS REJECTED" in retry and "value 9 is not on the scale" in retry
    assert "The output contract again" in retry
    assert all("BAD-OUTPUT-MARKER" not in m.content for m in second.messages)
    assert second.seed != first.seed


async def test_retry_keeps_earlier_problems_in_view(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    # Each retry is a fresh call, so a problem fixed on attempt 2 must stay in view on
    # attempt 3; ZeRO's methodology seat swapped one missing weakness for another.
    off_scale = {"events": [event("s1", "stance", criterion_id="q1", value=9)]}
    scripted_llm.add(on_attempt(1, off_scale), on_attempt(2, "not JSON"), on_attempt(3, answer()))
    out = await TurnExecutor(scripted_llm).execute(turn_request, make_ctx())

    assert out.status == "accepted" and out.attempts == 3
    _, second, third = (user_text(c) for c in scripted_llm.calls)
    assert "value 9 is not on the scale" in second and "Earlier attempts" not in second
    head, kept = third.split("Earlier attempts were also rejected for these. Keep them fixed:")
    assert "Your reply was not valid JSON" in head and "value 9 is not on the scale" not in head
    assert "value 9 is not on the scale" in kept


async def test_cut_off_reply_is_named_not_mined_for_a_nested_object(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    # job_ab68ebdf: a reply cut at max_tokens decoded as its first nested object, and the
    # retry was told to fix missing top-level keys instead of writing less.
    whole = json.dumps(answer())
    cut = Rule(tags={"attempt": "1"}, content=whole[: whole.rindex("]")], finish_reason="length")
    scripted_llm.add(cut, on_attempt(2, answer()))
    out = await TurnExecutor(scripted_llm).execute(turn_request, make_ctx())

    assert out.status == "accepted" and out.attempts == 2
    retry = user_text(scripted_llm.calls[1])
    assert "reached the output limit of 4096 tokens and was cut off" in retry
    assert "required property" not in retry


def test_parse_output_takes_only_a_top_level_object() -> None:
    assert parse_output('Here it is: {"a": {"b": 1}} done') == {"a": {"b": 1}}
    with pytest.raises(ValueError):
        parse_output('{"a": {"b": 1}, "c": [')


async def test_exhausted_attempts_fail(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    scripted_llm.add(Rule(content={"events": [event("x1", "ruling", text="no")]}))
    out = await TurnExecutor(scripted_llm).execute(turn_request, make_ctx())

    assert out.status == "failed" and out.attempts == 3 and len(scripted_llm.calls) == 3
    assert out.events == [] and out.violations and out.error is None
    assert out.output == {"events": [event("x1", "ruling", text="no")]}


@pytest.fixture
async def store(tmp_path: Path) -> AsyncIterator[Store]:
    s = await Store.open(tmp_path / "data" / "protoneo.db")
    try:
        yield s
    finally:
        await s.close()


async def test_source_search_then_verified_citation(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest, store: Store
) -> None:
    doc = "# Intro\n\nAlpha systems store checkpoints.\n\n## Method\n\nWe measure throughput.\n"
    row = await SourceService(store, parse_fn=parse).ingest_text(doc, title="doc")
    spans = [row_to_span(r) for r in await store.spans.list(row.source_id)]
    target = next(s for s in spans if "throughput" in s.text)
    search = ToolCall(id="call_1", name="source_search", arguments={"query": "throughput"})
    final = {
        "events": [
            event("c1", "claim", citations=[cite(f"s:{target.seq}", "We measure throughput")])
        ]
    }  # noqa: E501
    scripted_llm.add(
        Rule(when=lambda r: bool(r.tools), tool_calls=[search], times=1),
        Rule(when=lambda r: bool(r.tools), content="Found the passage."),
        Rule(when=lambda r: r.response_format is not None and not r.tools, content=final),
    )
    ctx = make_ctx(tools=["source.search"], store=store, spans=spans)
    out = await TurnExecutor(scripted_llm).execute(turn_request, ctx)

    assert out.status == "accepted", out.violations
    assert out.events[0].verification == "verified"
    assert out.events[0].citations[0].span_id == target.span_id
    first, second, last = scripted_llm.calls
    assert [t.name for t in first.tools] == ["source_search"] and first.response_format is None
    assert last.tools == [] and last.tool_choice == "none"
    tool_msg = next(m for m in last.messages if m.role == "tool")
    assert tool_msg.tool_call_id == "call_1" and f"⟦s:{target.seq}⟧" in tool_msg.content
    tool_entry = next(e for e in json.loads(out.transcript) if e["type"] == "tool_call")
    assert tool_entry["spans"][0] == target.span_id


@pytest.mark.parametrize(("measured", "expected"), [("37%", "verified"), ("27%", "partial")])
async def test_claim_numbers_must_come_from_the_evidence(
    make_ctx: Ctx, turn_request: TurnRequest, measured: str, expected: str
) -> None:
    span = Span(source_id="src1", span_id="sp_1", seq=1, kind="text",
                text=f"Misses fall by {measured} with the cache.")  # fmt: skip
    claim = event(
        "c1", "claim", text="Per Section 4.2 and Table 3, the cache cuts misses by 37%.",
        citations=[cite("s:1", "with the cache")],
    )  # fmt: skip
    llm = ScriptedLLM([Rule(content={"events": [claim]})])
    out = await TurnExecutor(llm).execute(turn_request, make_ctx(spans=[span]))
    (ev,) = out.events
    if expected == "verified":
        assert ev.verification == "verified" and "unsupported_numbers" not in ev.ext
    else:
        assert ev.verification == "partially_verified"
        assert ev.ext["unsupported_numbers"] == ["37%"]


class StrictPolicy(GenericPolicy):
    strictness: ClassVar[Strictness] = "strict"


async def test_unverified_quote_flag_commits_strict_retries(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    wrong = answer(quote="checkpoints are written hourly to remote object storage")
    scripted_llm.add(on_attempt(1, wrong), on_attempt(2, answer()))

    flagged = await TurnExecutor(scripted_llm).execute(turn_request, make_ctx())
    assert flagged.status == "accepted" and flagged.attempts == 1
    assert flagged.events[0].verification == "unverified"
    assert flagged.events[0].citations[0].status == "unverified"

    strict_llm = ScriptedLLM([on_attempt(1, wrong), on_attempt(2, answer())])
    strict = await TurnExecutor(strict_llm).execute(turn_request, make_ctx(policy=StrictPolicy()))
    assert strict.status == "accepted" and strict.attempts == 2
    assert "does not appear in that span" in user_text(strict_llm.calls[1])
    assert strict.events[0].verification == "verified"


async def test_anonymized_label_maps_back_to_participant(
    scripted_llm: ScriptedLLM, make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    ctx = make_ctx()
    view = LedgerView.build(
        ctx.ledger, viewer_id="p_a", visibility="anonymized", participants=ctx.spec.participants,
        seed=ctx.spec.seed,
    )  # fmt: skip
    label = view.label_for("p_b")
    ask = {"events": [event("q1", "question", addressed_to=[label], text="Which nodes?")]}
    scripted_llm.add(Rule(content=ask))
    out = await TurnExecutor(scripted_llm).execute(turn_request, ctx)

    assert out.status == "accepted" and out.events[0].addressed_to == ["p_b"]
    assert label in user_text(scripted_llm.calls[0])


async def test_context_budget_and_served_model_fail_the_turn(
    make_ctx: Ctx, turn_request: TurnRequest
) -> None:
    small = ModelInfo(
        model_id="local/model-x", provider="scripted", max_context=2000, locality="local"
    )
    tight = ScriptedLLM([Rule(content=answer())], models={"local/model-x": small})
    out = await TurnExecutor(tight).execute(turn_request, make_ctx())
    assert out.status == "failed" and out.attempts == 0 and tight.calls == []
    assert out.error is not None and out.error.startswith("ContextBudgetExceeded")

    swapped = ScriptedLLM([Rule(content=answer(), model_served="other/model")])
    out = await TurnExecutor(swapped).execute(turn_request, make_ctx())
    assert out.status == "failed" and out.attempts == 1 and len(swapped.calls) == 1
    assert out.error is not None and out.error.startswith("ServedModelMismatch")
