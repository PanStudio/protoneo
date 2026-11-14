"""Reading room API: notes, conversations and the grounded answer stream.

The reader runs on a ScriptedLLM behind a lineup that binds the ``reader`` role.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from protoneo.api.factory import create_app
from protoneo.core.clock import now_iso
from protoneo.llm.cache import export_cassette, import_cassette
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.policy.generic import GenericPolicy
from protoneo.probes.reader.check import FULL_REFUSAL, PACK_REFUSAL
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import parse
from protoneo.store import LedgerRow, RunRow

LINEUP = {
    "name": "reading",
    "gateway": {"base_url_env": "READING_URL", "api_key_env": "READING_KEY"},
    "nodes": {"local": {"resident_models": 1}},
    "models": {
        "m": {
            "route": "local/reader", "node": "local", "family": "fam", "context_window": 32768,
            "capabilities": {"json_schema": True}, "max_tokens": 2048,
        }
    },
    "roles": {"reader": "m"},
}  # fmt: skip

TEXT = """# Method

The cache flushes every second under load.

Writers batch 64 records before each flush.

# Results

Latency fell by 38 percent with batching.
"""


async def _source(ctx: KernelContext) -> str:
    row = await ctx.sources.ingest_text(TEXT, title="Notes fixture")
    assert row.status == "ready"
    return row.source_id


async def test_note_lifecycle_and_quote_status(api: httpx.AsyncClient, ctx: KernelContext) -> None:
    sid = await _source(ctx)
    spans = await ctx.sources.spans(sid)
    flush = next(s for s in spans if "flushes" in s.text)
    batch = next(s for s in spans if "Writers" in s.text)
    url = f"/api/v1/sources/{sid}/notes"

    made = await api.post(
        url, json={"span_ids": [f"s:{flush.seq}"], "quote": "flushes  every second", "body": "a"}
    )
    assert made.status_code == 201, made.text
    note = made.json()
    assert note["anchor"] == {
        "span_ids": [flush.span_id], "quote": "flushes  every second", "quote_status": "verified",
    }  # fmt: skip
    across = await api.post(
        url,
        json={
            "span_ids": [batch.span_id, flush.span_id],
            "quote": "under load. Writers batch",
            "body": "b",
        },
    )
    assert across.json()["anchor"]["quote_status"] == "verified"
    assert across.json()["anchor"]["span_ids"] == [flush.span_id, batch.span_id]
    wrong = await api.post(url, json={"quote": "flushes every minute", "body": "c"})
    assert wrong.json()["anchor"] == {
        "span_ids": [], "quote": "flushes every minute", "quote_status": "unverified",
    }  # fmt: skip

    page = (await api.get(url, params={"limit": 2})).json()
    assert [n["body"] for n in page["items"]] == ["a", "b"] and page["next_cursor"] == "2"
    rest = (await api.get(url, params={"cursor": page["next_cursor"]})).json()
    assert [n["body"] for n in rest["items"]] == ["c"] and rest["next_cursor"] is None

    edited = await api.patch(f"{url}/{note['note_id']}", json={"body": "edited"})
    assert edited.json()["body"] == "edited" and edited.json()["anchor"] == note["anchor"]
    assert edited.json()["updated_at"] >= note["updated_at"]
    assert (await api.delete(f"{url}/{note['note_id']}")).status_code == 204
    assert (await api.delete(f"{url}/{note['note_id']}")).status_code == 404


async def test_note_refuses_foreign_spans_and_sources(
    api: httpx.AsyncClient, ctx: KernelContext
) -> None:
    sid = await _source(ctx)
    url = f"/api/v1/sources/{sid}/notes"
    foreign = await api.post(url, json={"span_ids": ["s:999"], "body": "x"})
    assert foreign.status_code == 422 and "s:999" in foreign.json()["detail"]
    assert (await api.get("/api/v1/sources/src_nope/notes")).status_code == 404
    for cursor in ("abc", "²", "9" * 20):
        for listing in (url, f"/api/v1/sources/{sid}/conversations"):
            assert (await api.get(listing, params={"cursor": cursor})).status_code == 422
    nested = await api.post(url, json={"anchor": {"span_ids": ["s:1"]}, "body": "x"})
    assert nested.status_code == 422 and "anchor" in nested.json()["detail"]
    assert (await api.get(url)).json()["items"] == []
    other = (await ctx.sources.ingest_text("Another text.", title="Other")).source_id
    note = (await api.post(url, json={"body": "mine"})).json()
    moved = await api.patch(f"/api/v1/sources/{other}/notes/{note['note_id']}", json={"body": "y"})
    assert moved.status_code == 404


# The reader


@pytest.fixture
def gated(llm: ScriptedLLM, kit: Any) -> Any:
    return kit.Gated(llm, lambda req: False)


def _lineup(home: Path) -> None:
    (home / "lineups").mkdir(parents=True)
    (home / "lineups" / "reading.yaml").write_text(yaml.safe_dump(LINEUP))


@pytest.fixture
async def ctx(isolated_env: Path, gated: Any) -> AsyncIterator[KernelContext]:
    """Captures every model call, as ``protoneo serve`` does by default."""
    _lineup(isolated_env)
    context = await build_context(
        isolated_env, gated, policies={"generic": GenericPolicy()}, parse_fn=parse,
        lineup="reading", llm_cache="capture",
    )  # fmt: skip
    try:
        yield context
    finally:
        await context.close()


def _answer(*paragraphs: tuple[str, str, str], coverage: str = "answered") -> dict[str, Any]:
    return {
        "paragraphs": [
            {"text": text, "cites": [{"span_id": span, "event_id": None, "quote": quote}]}
            for text, span, quote in paragraphs
        ],
        "coverage": coverage,
        "unstated": "",
    }


async def _ask(api: httpx.AsyncClient, cid: str, **body: Any) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    url = f"/api/v1/conversations/{cid}/exchanges"
    async with api.stream("POST", url, json=body) as response:
        assert response.status_code == 200, await response.aread()
        assert response.headers["content-type"].startswith("text/event-stream")
        data: list[str] = []
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                data.append(line[5:].lstrip())
            elif not line and data:
                events.append(json.loads("\n".join(data)))
                data = []
    return events


async def _span(ctx: KernelContext, sid: str, needle: str) -> str:
    return next(f"s:{s.seq}" for s in await ctx.sources.spans(sid) if needle in s.text)


async def _conversation(api: httpx.AsyncClient, sid: str, **body: Any) -> str:
    made = await api.post(f"/api/v1/sources/{sid}/conversations", json=body)
    assert made.status_code == 201, made.text
    cid: str = made.json()["conversation_id"]
    return cid


def _reader(llm: ScriptedLLM, content: Any, attempt: str | None = None, chunks: int = 7) -> None:
    tags = {"kind": "reader"} | ({"attempt": attempt} if attempt else {})
    llm.add(Rule(tags=tags, content=content, chunks=chunks))


async def test_answer_streams_verifies_and_persists(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM
) -> None:
    sid = await _source(ctx)
    spans = await ctx.sources.spans(sid)
    latency = next(s for s in spans if "Latency" in s.text)
    _reader(llm, _answer(("Batching cut latency by 38 percent.", f"s:{latency.seq}",
                          "Latency fell by 38 percent with batching")))  # fmt: skip
    assert (await api.get("/api/v1/reader")).json()["model"] == "local/reader"
    cid = await _conversation(api, sid)

    events = await _ask(api, cid, question="How much did batching help?",
                        span_ids=[latency.span_id], quote="38 percent")  # fmt: skip
    kinds = [e["event"] for e in events]
    assert kinds[0] == "started" and kinds[-1] == "done" and "unstated" not in kinds
    assert {"reading", "thinking", "writing", "verifying"} <= {
        e["phase"] for e in events if e["event"] == "status"
    }
    streamed = "".join(e["text"] for e in events if e["event"] == "delta")
    assert streamed == "Batching cut latency by 38 percent."
    done = events[-1]["exchange"]
    answer = done["answer"]
    assert done["status"] == "complete" and done["anchor"]["quote_status"] == "verified"
    assert answer["grounded"] and answer["attempts"] == 1 and answer["flags"] == []
    assert answer["source_coverage"].startswith("the whole source")
    assert answer["paragraphs"][0]["citations"][0] == {
        "span_id": latency.span_id, "event_id": None, "status": "verified",
        "quote": "Latency fell by 38 percent with batching",
    }  # fmt: skip
    saved = await api.get(f"/api/v1/conversations/{cid}/exchanges/{done['exchange_id']}")
    assert saved.json() == done
    detail = (await api.get(f"/api/v1/conversations/{cid}")).json()
    assert detail["title"] == "How much did batching help?" and detail["exchange_count"] == 1

    request = llm.calls[-1]
    assert request.tags["conversation_id"] == cid and request.response_format is not None
    system, first = request.messages
    # Source text is data: it opens the user turn and never reaches the system role.
    assert system.role == "system" and "Latency fell" not in system.content
    assert first.role == "user" and first.content.startswith("SOURCE: the whole source")
    assert "The question is about this passage" in first.content
    source = first.content[: first.content.index("\n\nQuestion:")]
    assert "Latency fell by 38 percent with batching" in source

    await _ask(api, cid, question="And the flush interval?")
    follow = llm.calls[-1]
    assert [m.role for m in follow.messages] == ["system", "user", "assistant", "user"]
    assert "Latency fell by 38 percent" in follow.messages[2].content
    assert follow.messages[0] == system
    assert follow.messages[1].content.startswith(f"{source}\n\nQuestion: How much")


async def test_failed_checks_get_one_repair(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM
) -> None:
    sid = await _source(ctx)
    latency = await _span(ctx, sid, "Latency")
    bad = _answer(("Batching cut latency by 45 percent.", latency, "fell by 45 percent"))
    good = _answer(("Batching cut latency by 38 percent.", latency, "fell by 38 percent"))
    _reader(llm, bad, attempt="1")
    _reader(llm, good, attempt="2")
    cid = await _conversation(api, sid)

    events = await _ask(api, cid, question="How much did batching help?")
    restart = next(e for e in events if e["event"] == "restart")
    assert restart["attempt"] == 2 and "45" in restart["reason"]
    assert {e["attempt"] for e in events if e["event"] == "delta"} == {1, 2}
    answer = events[-1]["exchange"]["answer"]
    assert answer["attempts"] == 2 and answer["grounded"]
    repair = llm.calls[-1].messages[-1].content
    assert "rejected" in repair and "Batching cut latency by 45" not in repair


async def test_a_whole_source_refusal_never_speaks_of_supplied_passages(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM
) -> None:
    sid = await _source(ctx)
    refusal = {"paragraphs": [], "coverage": "not_stated",
               "unstated": "The supplied passages do not establish this."}  # fmt: skip
    _reader(llm, refusal)
    cid = await _conversation(api, sid)

    events = await _ask(api, cid, question="Which disks were used?")
    assert [e["text"] for e in events if e["event"] == "unstated"] == ["The source does not say."]
    done = events[-1]["exchange"]
    answer = done["answer"]
    assert answer["source_coverage"].startswith("the whole source")
    assert answer["unstated"] == "The source does not say." and answer["paragraphs"] == []
    assert answer["flags"] == ["refusal_normalized"]
    assert answer["grounded"] and answer["attempts"] == 1
    saved = await api.get(f"/api/v1/conversations/{cid}/exchanges/{done['exchange_id']}")
    assert saved.json() == done


async def test_a_supplied_passages_refusal_never_speaks_for_the_whole_source(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM
) -> None:
    trial = "Trial {} kept the cache warm for the whole hour. " * 8
    filler = "\n\n".join(trial.format(*[i] * 8) for i in range(300))
    row = await ctx.sources.ingest_text(f"{TEXT}\n# Trials\n\n{filler}\n", title="Long")
    _reader(llm, {"paragraphs": [], "coverage": "not_stated", "unstated": FULL_REFUSAL})
    cid = await _conversation(api, row.source_id)

    events = await _ask(api, cid, question="Which disks were used?")
    assert [e["text"] for e in events if e["event"] == "unstated"] == [PACK_REFUSAL]
    answer = events[-1]["exchange"]["answer"]
    assert not answer["source_coverage"].startswith("the whole source")
    assert answer["unstated"] == PACK_REFUSAL and answer["flags"] == ["refusal_normalized"]
    assert answer["grounded"] and answer["attempts"] == 1
    assert "Only these spans were supplied" in llm.calls[-1].messages[1].content


async def test_problems_left_after_the_last_repair_stay_on_the_answer(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM
) -> None:
    sid = await _source(ctx)
    latency = await _span(ctx, sid, "Latency")
    _reader(llm, _answer(("", latency, "Latency fell by 38 percent")))
    cid = await _conversation(api, sid)
    events = await _ask(api, cid, question="How much did batching help?")
    done = events[-1]["exchange"]
    answer = done["answer"]
    assert done["status"] == "complete" and answer["attempts"] == 2
    assert answer["paragraphs"][0]["citations"][0]["status"] == "verified"
    assert not answer["grounded"] and not answer["paragraphs"][0]["grounded"]
    assert answer["problems"] == ["paragraph 1 has no text"]


async def test_a_refusal_with_extra_words_is_repaired_to_the_stock_refusal(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM
) -> None:
    sid = await _source(ctx)
    padded = {"paragraphs": [], "coverage": "not_stated",
              "unstated": "The source does not say. Throughput was 99999 ops/s."}  # fmt: skip
    _reader(llm, padded, attempt="1")
    _reader(llm, padded | {"unstated": "The source does not say."}, attempt="2")
    cid = await _conversation(api, sid)
    events = await _ask(api, cid, question="What throughput did it reach?")
    answer = events[-1]["exchange"]["answer"]
    assert answer["attempts"] == 2 and answer["grounded"] and answer["problems"] == []
    assert 'holds only "The source does not say."' in llm.calls[-1].messages[-1].content
    shown = [(e["event"], e.get("attempt"), e.get("text")) for e in events
             if e["event"] in ("unstated", "restart", "done")]  # fmt: skip
    assert shown == [
        ("unstated", 1, padded["unstated"]), ("restart", 2, None),
        ("unstated", 2, "The source does not say."), ("done", None, None),
    ]  # fmt: skip
    assert not any(e["event"] == "delta" for e in events)


async def test_unparseable_answers_fail_the_exchange(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM
) -> None:
    sid = await _source(ctx)
    _reader(llm, "I think it helped a lot.")
    cid = await _conversation(api, sid)
    events = await _ask(api, cid, question="Did it help?")
    assert events[-1]["event"] == "error" and "answer format" in events[-1]["detail"]
    stored = (await api.get(f"/api/v1/conversations/{cid}")).json()["exchanges"][0]
    assert stored["status"] == "failed" and stored["answer"] is None
    assert "answer format" in stored["error"]


async def test_a_store_that_cannot_record_the_answer_still_ends_the_stream(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid = await _source(ctx)
    writers = await _span(ctx, sid, "Writers")
    _reader(llm, _answer(("Writers batch records.", writers, "Writers batch 64 records")))
    cid = await _conversation(api, sid)

    async def broken(*_: Any) -> bool:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(ctx.store.reading, "finish_exchange", broken)
        async with asyncio.timeout(5):
            events = await _ask(api, cid, question="What do writers do?")
    assert events[-1]["event"] == "error" and "disk full" in events[-1]["detail"]
    assert (await _ask(api, cid, question="And now?"))[-1]["event"] == "done"


async def test_one_question_at_a_time(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM, gated: Any, kit: Any
) -> None:
    sid = await _source(ctx)
    writers = await _span(ctx, sid, "Writers")
    _reader(llm, _answer(("Writers batch records.", writers, "Writers batch 64 records")))
    gated.block = lambda req: req.tags.get("kind") == "reader"
    cid = await _conversation(api, sid)
    first = asyncio.create_task(_ask(api, cid, question="What do writers do?"))
    await kit.until(lambda: gated.waiting == 1)
    again = await api.post(f"/api/v1/conversations/{cid}/exchanges", json={"question": "Q?"})
    assert again.status_code == 409
    assert (await api.delete(f"/api/v1/conversations/{cid}")).status_code == 409
    foreign = await api.post(
        f"/api/v1/conversations/{cid}/exchanges", json={"question": "Q?", "span_ids": ["s:99"]}
    )
    assert foreign.status_code == 409
    gated.gate.set()
    assert (await first)[-1]["event"] == "done"
    foreign = await api.post(
        f"/api/v1/conversations/{cid}/exchanges", json={"question": "Q?", "span_ids": ["s:99"]}
    )
    assert foreign.status_code == 422
    assert (await api.delete(f"/api/v1/conversations/{cid}")).status_code == 204
    assert (await api.get(f"/api/v1/conversations/{cid}")).status_code == 404


async def test_answers_without_a_listener_and_interrupts_on_close(
    ctx: KernelContext, llm: ScriptedLLM, gated: Any, kit: Any
) -> None:
    sid = await _source(ctx)
    writers = await _span(ctx, sid, "Writers")
    _reader(llm, _answer(("Writers batch records.", writers, "Writers batch 64 records")))
    conversation = await ctx.reader.create(sid, None, "t")
    session = await ctx.reader.ask(conversation.conversation_id, "What do writers do?", [], None)

    async def complete() -> bool:
        x = await ctx.reader.exchange(conversation.conversation_id, session.exchange.exchange_id)
        return x.status == "complete"

    await kit.until(complete)

    gated.block = lambda req: req.tags.get("kind") == "reader"
    held = await ctx.reader.ask(conversation.conversation_id, "Again?", [], None)
    await kit.until(lambda: gated.waiting == 1)
    await ctx.reader.close()
    final = await ctx.reader.exchange(conversation.conversation_id, held.exchange.exchange_id)
    assert final.status == "interrupted" and final.error


async def _bind_run(ctx: KernelContext, kit: Any, sid: str, status: str) -> LedgerRow:
    """Run ``run_r`` over ``sid`` with one member's stance in its record."""
    run = RunRow(
        run_id="run_r", app="generic", spec=kit.generic_spec(sid), spec_hash="h",
        status=status, created_at=now_iso(),
    )  # fmt: skip
    event = LedgerRow(
        speaker="p_a", kind="stance", criterion_id="q1", value=3, verification="verified",
        text="Batching looks sound given the latency drop.",
        citations=[{"span_id": await _span(ctx, sid, "Latency"), "quote": "38"}],
    )  # fmt: skip
    async with ctx.store.tx() as tx:
        await ctx.store.runs.insert(tx, run)
        [stored] = await ctx.store.ledger.append(tx, "run_r", [event])
    return stored


async def _run_rows(ctx: KernelContext, run_id: str) -> dict[str, list[tuple[Any, ...]]]:
    """Every row the run owns, to show the reader writes none of them."""
    rows: dict[str, list[tuple[Any, ...]]] = {}
    for table in ("runs", "steps", "turns", "ledger", "events"):
        sql = f"SELECT * FROM {table} WHERE run_id = ?"
        rows[table] = [tuple(r) for r in await ctx.store.db.fetchall(sql, (run_id,))]
    return rows


async def test_run_bound_conversation_cites_record_events(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM, kit: Any
) -> None:
    sid = await _source(ctx)
    other = (await ctx.sources.ingest_text("Another text.", title="Other")).source_id
    stored = await _bind_run(ctx, kit, sid, "completed")
    wrong = await api.post(f"/api/v1/sources/{other}/conversations", json={"run_id": "run_r"})
    assert wrong.status_code == 422
    cid = await _conversation(api, sid, run_id="run_r")

    def reply(req: LLMRequest) -> dict[str, Any]:
        return {
            "paragraphs": [{
                "text": "One participant judged batching sound.",
                "cites": [{"span_id": None, "event_id": stored.event_id,
                           "quote": "Batching looks sound"}],
            }],
            "coverage": "answered", "unstated": "",
        }  # fmt: skip

    _reader(llm, reply)
    events = await _ask(api, cid, question="What did the panel think?")
    answer = events[-1]["exchange"]["answer"]
    assert answer["grounded"] and answer["record_coverage"] == "all 1 events"
    assert answer["paragraphs"][0]["citations"][0]["status"] == "verified"
    system, first = (m.content for m in llm.calls[-1].messages)
    shown = f"{stored.event_id} | p_a (member) | stance q1=3"
    assert "RECORD" in first and shown in first and shown not in system


async def test_a_titled_conversation_is_found_again_in_one_read(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM, kit: Any
) -> None:
    sid = await _source(ctx)
    url = f"/api/v1/sources/{sid}/conversations/latest"
    assert (await api.get(url, params={"title": "§ topic"})).json() is None
    asked = await _conversation(api, sid, title="§ topic")
    await _conversation(api, sid, title="§ topic")
    await _conversation(api, sid, title="§ elsewhere")
    await _bind_run(ctx, kit, sid, "completed")
    bound = await _conversation(api, sid, title="§ topic", run_id="run_r")
    latency = await _span(ctx, sid, "Latency")
    _reader(llm, _answer(("It fell.", latency, "Latency fell by 38 percent with batching")))
    await _ask(api, asked, question="Q?")

    found = await api.get(url, params={"title": "§ topic"})
    assert found.status_code == 200
    assert found.json()["conversation_id"] == asked
    assert [e["question"] for e in found.json()["exchanges"]] == ["Q?"]
    on_run = (await api.get(url, params={"title": "§ topic", "run_id": "run_r"})).json()
    assert on_run["conversation_id"] == bound and on_run["exchanges"] == []
    assert (await api.get(url, params={"title": "§ top"})).json() is None
    assert (await api.get(url)).status_code == 422
    gone = await api.get("/api/v1/sources/src_nope/conversations/latest", params={"title": "x"})
    assert gone.status_code == 404


async def test_record_is_read_only_and_reloaded_for_each_question_of_a_live_run(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM, kit: Any
) -> None:
    sid = await _source(ctx)
    first = await _bind_run(ctx, kit, sid, "running")
    cid = await _conversation(api, sid, run_id="run_r")
    latency = await _span(ctx, sid, "Latency")
    cite = {"event_id": first.event_id, "quote": "Batching looks sound"}

    def reply(req: LLMRequest) -> dict[str, Any]:
        return {
            "paragraphs": [{
                "text": "Latency fell by 38 percent, and one member weighed in.",
                "cites": [{"span_id": latency, "event_id": None,
                           "quote": "Latency fell by 38 percent"},
                          {"span_id": None, **cite}],
            }],
            "coverage": "answered", "unstated": "",
        }  # fmt: skip

    _reader(llm, reply)
    before = await _run_rows(ctx, "run_r")
    done = (await _ask(api, cid, question="What did the panel think?"))[-1]["exchange"]
    assert done["answer"]["grounded"] and done["answer"]["record_coverage"] == "all 1 events"
    on_span, on_event = done["answer"]["paragraphs"][0]["citations"]
    assert on_span["status"] == "verified" and on_span["event_id"] is None
    assert on_event == {"span_id": None, "event_id": first.event_id,
                        "quote": "Batching looks sound", "status": "verified"}  # fmt: skip
    url = f"/api/v1/conversations/{cid}/exchanges/{done['exchange_id']}"
    assert (await api.get(url)).json() == done
    assert await _run_rows(ctx, "run_r") == before

    late = LedgerRow(
        speaker="p_b", kind="challenge", targets=[first.event_id],
        verification="not_applicable", text="The flush interval was never varied.",
    )  # fmt: skip
    async with ctx.store.tx() as tx:
        [late] = await ctx.store.ledger.append(tx, "run_r", [late])
    before = await _run_rows(ctx, "run_r")
    cite.update(event_id=late.event_id, quote="never varied")
    again = (await _ask(api, cid, question="Any objection?"))[-1]["exchange"]["answer"]
    assert again["grounded"] and again["record_coverage"] == "all 2 events"
    assert again["paragraphs"][0]["citations"][1]["event_id"] == late.event_id
    assert f"{late.event_id} | p_b (member) | challenge" in llm.calls[-1].messages[1].content

    cite.update(event_id="e99")
    missing = (await _ask(api, cid, question="And e99?"))[-1]["exchange"]["answer"]
    assert not missing["grounded"]
    assert any("event e99 is not in the record" in p for p in missing["problems"])
    assert await _run_rows(ctx, "run_r") == before


async def test_reader_exchanges_replay_offline_from_a_cassette(
    api: httpx.AsyncClient, ctx: KernelContext, llm: ScriptedLLM, tmp_path: Path
) -> None:
    sid = await _source(ctx)
    latency = await _span(ctx, sid, "Latency")
    _reader(llm, _answer(("Batching cut latency by 38 percent.", latency,
                          "Latency fell by 38 percent with batching")))  # fmt: skip
    live = await _ask(api, await _conversation(api, sid), question="How much did it help?")
    cassette = tmp_path / "reader.jsonl.gz"
    assert await export_cassette(ctx.store, cassette, source_id="src_other") == 0
    assert await export_cassette(ctx.store, cassette, source_id=sid) == 1
    assert llm.count(kind="reader") == 1

    home = tmp_path / "offline"
    _lineup(home)
    offline = await build_context(
        home, None, parse_fn=parse, lineup="reading", db_path=home / "offline.db",
        llm_cache="replay_strict",
    )  # fmt: skip
    try:
        assert await import_cassette(offline.store, cassette) == 1
        replayed = await _ask_offline(offline, question="How much did it help?")
    finally:
        await offline.close()
    assert [e["event"] for e in replayed].count("delta") > 1
    assert replayed[-1]["exchange"]["answer"] == live[-1]["exchange"]["answer"]
    assert llm.count(kind="reader") == 1


async def _ask_offline(ctx: KernelContext, question: str) -> list[dict[str, Any]]:
    app = create_app(ctx, [], legacy=False, cors_origins=[])
    async with app.router.lifespan_context(app):
        headers = {"Authorization": f"Bearer {app.state.token}"}
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", headers=headers
        ) as api:
            sid = await _source(ctx)
            return await _ask(api, await _conversation(api, sid), question=question)
