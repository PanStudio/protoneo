"""A batch launched through the API: uploaded paths stay inside the batch folder, packets
group as the command line groups them, and each run gets one report from the worker."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.review.manifest import ReviewApp
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
PREFIX = "/api/v1/apps/review"


@pytest.mark.asyncio
async def test_batch_upload_groups_packets_and_runs_them(
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    review = ReviewApp()
    ctx = await build_context(
        lineup_home, ScriptedLLM(default=review_responder), manifests=[review.manifest()],
        lineup="synthetic", parse_fn=parse,
    )  # fmt: skip
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    paper = FIXTURE.read_bytes()
    files = [
        ("files", ("packets/p1/p1.md", paper, "text/markdown")),
        ("files", ("packets/p2/p2.md", paper, "text/markdown")),
        ("files", ("packets/p2/p2_review.txt", b"not a document", "text/plain")),
        ("files", ("packets/../../escape.md", paper, "text/markdown")),
        ("files", ("packets/.hidden/h.md", paper, "text/markdown")),
    ]
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                data = {"program_id": "self_check", "concurrency": "2", "label": "lab drafts"}
                made = await client.post(f"{PREFIX}/batches", data=data, files=files)
                assert made.status_code == 201, made.text
                batch_id = made.json()["batch_id"]
                for _ in range(200):
                    got = (await client.get(f"{PREFIX}/batches/{batch_id}")).json()
                    if not got["running"]:
                        break
                    await asyncio.sleep(0.05)
                await review.worker(ctx).idle()
                again = await client.post(f"{PREFIX}/batches/{batch_id}/resume", json={})
                listed = (await client.get(f"{PREFIX}/batches")).json()
                runs = [i["run_id"] for i in got["items"]]
                reports = [await ctx.reports.latest_for_run(r) for r in runs]
    finally:
        await ctx.close()

    assert [i["item_key"] for i in got["items"]] == ["p1", "p2"]
    assert got["counts"] == {"completed": 2} and got["label"] == "lab drafts"
    assert [[r.template_id for r in rs] for rs in reports] == [["author_report"]] * 2
    assert again.status_code == 202 and [b["batch_id"] for b in listed] == [batch_id]
    stored = lineup_home / "data" / "batches"
    assert not (lineup_home / "escape.md").exists() and not list(lineup_home.glob("data/*.md"))
    assert sorted(p.name for p in stored.rglob("*.*")) == ["p1.md", "p2.md"]
