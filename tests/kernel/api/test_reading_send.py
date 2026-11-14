"""Sending a private note into a run: only on request, as the human participant's own
event, citing the note's anchor, with the note left private and unchanged."""

from __future__ import annotations

from typing import Any

import httpx

from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.clock import now_iso
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import KernelContext
from protoneo.store import RunRow

LONG = " ".join(f"step{i} of the long procedure" for i in range(40))
TEXT = f"""# Method

The cache flushes every second under load.

Writers batch 64 records before each flush.

{LONG}
"""
HUMAN = {"participant_id": "p_h", "kind": "human", "role": "chair", "capabilities": ["moderate"]}


async def _run(
    ctx: KernelContext, kit: Any, run_id: str, sid: str, status: str = "running", human: bool = True
) -> None:
    spec = kit.generic_spec(sid)
    if human:
        spec["participants"].append(HUMAN)
    row = RunRow(run_id=run_id, app="generic", spec=spec, status=status, created_at=now_iso(),
                 spec_hash=sha256_hex(canonical_json(spec)))  # fmt: skip
    async with ctx.store.tx() as tx:
        await ctx.store.runs.insert(tx, row)


async def _setup(ctx: KernelContext, kit: Any) -> tuple[str, dict[str, str]]:
    sid = (await ctx.sources.ingest_text(TEXT, title="Send fixture")).source_id
    await _run(ctx, kit, "run_s", sid)
    spans = await ctx.sources.spans(sid)
    ids = {
        key: next(s.span_id for s in spans if needle in s.text)
        for key, needle in (("flush", "flushes"), ("batch", "Writers"), ("long", "step0"))
    }
    return sid, ids


async def _note(api: httpx.AsyncClient, sid: str, **body: Any) -> str:
    made = await api.post(f"/api/v1/sources/{sid}/notes", json={"body": "Why every second?"} | body)
    assert made.status_code == 201, made.text
    note_id: str = made.json()["note_id"]
    return note_id


def _send(api: httpx.AsyncClient, sid: str, note_id: str, **body: Any) -> Any:
    url = f"/api/v1/sources/{sid}/notes/{note_id}/send"
    return api.post(url, json={"run_id": "run_s"} | body)


async def test_a_sent_note_is_the_human_participants_cited_event(
    api: httpx.AsyncClient, ctx: KernelContext, kit: Any, llm: ScriptedLLM
) -> None:
    sid, ids = await _setup(ctx, kit)
    note_id = await _note(api, sid, span_ids=[ids["flush"]], quote="flushes  every second")
    before = (await api.get(f"/api/v1/sources/{sid}/notes")).json()

    sent = await _send(api, sid, note_id, addressed_to=["p_a"])
    assert sent.status_code == 201, sent.text
    event = sent.json()
    assert (event["speaker"], event["kind"], event["text"]) == (
        "p_h",
        "question",
        "Why every second?",
    )
    assert event["addressed_to"] == ["p_a"] and event["tags"] == ["intervention"]
    assert event["ext"] == {"note_id": note_id, "source_id": sid}
    assert event["verification"] == "verified"
    assert [(c["span_id"], c["quote"], c["status"]) for c in event["citations"]] == [
        (ids["flush"], "flushes every second", "verified")
    ]

    again = (await _send(api, sid, note_id, kind="note")).json()
    assert again["kind"] == "note" and again["event_id"] != event["event_id"]
    ledger = await ctx.store.ledger.read("run_s")
    assert [r.event_id for r in ledger] == [event["event_id"], again["event_id"]]
    assert (await api.get(f"/api/v1/sources/{sid}/notes")).json() == before
    assert llm.calls == []


async def test_a_sent_note_cites_whatever_its_anchor_can_verify(
    api: httpx.AsyncClient, ctx: KernelContext, kit: Any
) -> None:
    sid, ids = await _setup(ctx, kit)

    async def cites(**anchor: Any) -> tuple[str, list[tuple[str, str, str]]]:
        event = (await _send(api, sid, await _note(api, sid, **anchor))).json()
        found = [(c["span_id"], c["quote"], c["status"]) for c in event["citations"]]
        return event["verification"], found

    opening = "Writers batch 64 records before each flush."
    assert await cites(span_ids=[ids["batch"]]) == (
        "verified",
        [(ids["batch"], opening, "verified")],
    )
    assert await cites(quote="64 records") == (
        "verified",
        [(ids["batch"], "64 records", "verified")],
    )
    crossing = [(ids["flush"], "under load. Writers batch", "verified")]
    assert await cites(quote="under load. Writers batch") == ("verified", crossing)
    assert await cites(quote="never written here") == ("not_applicable", [])
    assert await cites() == ("not_applicable", [])
    verification, [(span, quote, status)] = await cites(span_ids=[ids["long"]], quote=LONG)
    assert (span, status) == (ids["long"], "verified")
    assert len(quote) <= 600 and LONG.startswith(quote) and LONG[len(quote)] == " "


async def test_a_note_is_sent_only_where_a_human_participant_may_speak(
    api: httpx.AsyncClient, ctx: KernelContext, kit: Any
) -> None:
    sid, _ = await _setup(ctx, kit)
    other = (await ctx.sources.ingest_text("Another text.", title="Other")).source_id
    await _run(ctx, kit, "run_other", other)
    await _run(ctx, kit, "run_done", sid, status="completed")
    await _run(ctx, kit, "run_ai", sid, human=False)
    note_id = await _note(api, sid)

    async def status(source: str = sid, note: str = note_id, **body: Any) -> int:
        code: int = (await _send(api, source, note, **body)).status_code
        return code

    assert await status(note="note_nope") == 404
    assert await status(source=other) == 404
    assert await status(run_id="run_nope") == 422
    assert await status(run_id="run_other") == 422
    assert await status(addressed_to=["p_zz"]) == 422
    assert await status(kind="challenge") == 422
    assert await status(text="override") == 422
    assert await status(run_id="run_done") == 409
    assert await status(run_id="run_ai") == 409
    for run_id in ("run_s", "run_done", "run_ai"):
        assert await ctx.store.ledger.read(run_id) == []
