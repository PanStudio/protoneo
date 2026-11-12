"""Aids are token guarded, source scoped and explicitly paged."""

import httpx

from protoneo.runtime.context import KernelContext


async def test_aids_paging_and_missing_source(
    ctx: KernelContext, api: httpx.AsyncClient, client: httpx.AsyncClient
) -> None:
    source = await ctx.sources.ingest_text(
        "# Method\n\nLet x be the arrival rate. Let y be the service rate.", title="Synthetic"
    )
    url = f"/api/v1/sources/{source.source_id}/aids"
    assert (await client.get(url)).status_code == 401
    first = await api.get(url, params={"kind": "notation", "limit": 1})
    assert first.status_code == 200, first.text
    data = first.json()
    assert data["totals"]["notation"] == 2 and data["next_offset"] == 1
    assert data["sections"] == [] and len(data["notation"]) == 1
    second = (await api.get(url, params={"kind": "notation", "limit": 1, "offset": 1})).json()
    assert second["next_offset"] is None
    assert second["notation"][0]["term"] != data["notation"][0]["term"]
    assert (await api.get(url, params={"limit": 0})).status_code == 422
    assert (await api.get("/api/v1/sources/missing/aids")).status_code == 404
