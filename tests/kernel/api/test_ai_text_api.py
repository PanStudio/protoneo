"""The AI-text estimate is served for any stored source and for pasted text."""

import httpx

from protoneo.runtime.context import KernelContext


async def test_ai_text_for_a_source_and_for_pasted_text(
    ctx: KernelContext, api: httpx.AsyncClient, client: httpx.AsyncClient
) -> None:
    source = await ctx.sources.ingest_text("# Method\n\nWe measure latency.", title="Synthetic")
    url = f"/api/v1/sources/{source.source_id}/ai-text"
    assert (await client.get(url)).status_code == 401
    got = await api.get(url)
    assert got.status_code == 200, got.text
    assert got.json()["source_id"] == source.source_id
    assert (await api.get("/api/v1/sources/missing/ai-text")).status_code == 404
    pasted = await api.post("/api/v1/ai-text", json={"text": "Notably, this is pivotal."})
    assert pasted.status_code == 200 and pasted.json()["source_id"] is None
    assert (await api.post("/api/v1/ai-text", json={"text": ""})).status_code == 422
