"""A finished review over the kernel API: interview a panelist, export the author report."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from apps.review.orchestrate import finish_run
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import IngestOptions, parse

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
TOKEN = "t" * 43


@pytest.mark.asyncio
async def test_interview_and_exports_through_the_api(
    lineup_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_responder: Callable[[LLMRequest], dict[str, Any]],
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    manifest = ReviewApp().manifest()
    ctx = await build_context(
        lineup_home, ScriptedLLM(default=review_responder), manifests=[manifest],
        lineup="synthetic", parse_fn=parse,
    )  # fmt: skip
    try:
        source = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
        job = await launch(
            ctx, LaunchRequest(source_ids=[source.source_id], program_id="adaptive_venue", seed=3)
        )
        await ctx.runs.run_until_done(job.run_id)
        await finish_run(ctx, job.run_id)
        before = (await ctx.runs.record(job.run_id)).decisions
        app = create_app(ctx, [manifest], token=TOKEN, legacy=False)
        transport = httpx.ASGITransport(app=app)
        headers = {"Authorization": f"Bearer {TOKEN}"}
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1", headers=headers
        ) as api:
            run = f"/api/v1/runs/{job.run_id}"
            asked = await api.post(
                f"{run}/interviews",
                json={"participant_id": "p_skeptic", "question": "Why is the evaluation thin?"},
            )
            streamed = await _stream(
                api, f"{run}/interviews/stream",
                {"participant_id": "p_skeptic", "question": "Which baseline is missing?"},
            )  # fmt: skip
            nobody = await api.post(
                f"{run}/interviews/stream", json={"participant_id": "p_nobody", "question": "?"}
            )
            md = await api.get(f"{run}/export", params={"format": "markdown"})
            pdf = await api.get(f"{run}/export", params={"format": "pdf"})
            templates = await api.post(f"{run}/reports", json={"template_id": "nope"})
        after = (await ctx.runs.record(job.run_id)).decisions
    finally:
        await ctx.close()

    assert asked.status_code == 200, asked.text
    answer = asked.json()
    assert answer["status"] == "accepted" and answer["verification"] == "verified"
    assert after == before
    kinds = [kind for kind, _ in streamed]
    assert kinds[-1] == "done" and "error" not in kinds, streamed
    done = streamed[-1][1]["answer"]
    drafts: dict[int, str] = {}
    for kind, data in streamed:
        if kind == "draft":
            drafts[data["index"]] = drafts.get(data["index"], "") + data["text"]
    assert done["status"] == "accepted" and done["question"] == "Which baseline is missing?"
    assert drafts and any(text and text in done["text"] for text in drafts.values())
    assert nobody.status_code == 404 and "event-stream" not in nobody.headers["content-type"]
    assert md.status_code == 200 and b"| Criterion | Decision |" in md.content
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert templates.status_code == 404 and "author_report" in templates.text


async def _stream(
    api: httpx.AsyncClient, url: str, body: dict[str, Any]
) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    async with api.stream("POST", url, json=body) as response:
        assert response.status_code == 200, await response.aread()
        assert response.headers["content-type"].startswith("text/event-stream")
        kind, data = "", []
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                kind = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].lstrip())
            elif not line and data:
                events.append((kind, json.loads("\n".join(data))))
                kind, data = "", []
    return events
