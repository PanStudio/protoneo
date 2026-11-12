"""Reading room API: notes anchored to spans, verified selections, ownership checks."""

from __future__ import annotations

import httpx

from protoneo.runtime.context import KernelContext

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
    assert (await api.get(url, params={"cursor": "abc"})).status_code == 422

    other = (await ctx.sources.ingest_text("Another text.", title="Other")).source_id
    note = (await api.post(url, json={"body": "mine"})).json()
    moved = await api.patch(f"/api/v1/sources/{other}/notes/{note['note_id']}", json={"body": "y"})
    assert moved.status_code == 404
