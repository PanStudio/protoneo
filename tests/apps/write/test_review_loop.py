"""A real Review run hands one weakness to Write, then verifies the edited file."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import httpx
import pytest

from apps.review.jobs import LaunchRequest, launch
from apps.review.manifest import ReviewApp
from apps.write.manifest import WriteApp
from apps.write.preflight import AgentPreflight
from apps.write.verify import _archive_latex_project
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context
from protoneo.sources.latex import parse_latex
from protoneo.sources.parsers import parse
from tests.apps.review.conftest import LINEUP_YAML, review_respond

from .test_write_api import FakePreflight, FakeRunner

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
PREFIX = "/api/v1/apps/write"


def test_verification_archive_retains_included_latex(tmp_path: Path) -> None:
    fixture = Path(__file__).parents[2] / "fixtures" / "sources" / "latex_project"
    workspace = tmp_path / "manuscript"
    shutil.copytree(fixture, workspace)
    revised = workspace / "sections" / "design.tex"
    revised.write_text(revised.read_text() + "\nRevised uncertainty limitation.\n")
    (workspace / ".private.tex").write_text("Private draft.")
    archive = tmp_path / "verification.zip"

    _archive_latex_project(workspace, workspace / "main.tex", archive)
    segments, info = parse_latex(archive.name, path=str(archive))

    assert "sections/design.tex" in info["files"]
    assert info["unresolved_inputs"] == []
    assert any("Revised uncertainty limitation." in segment.text for segment in segments)
    assert ".private.tex" not in info["files"]


@pytest.mark.asyncio
async def test_review_write_verify_loop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    monkeypatch.setenv("PROTONEO_WRITE_ROOTS", str(tmp_path))
    (tmp_path / "lineups").mkdir()
    (tmp_path / "lineups" / "synthetic.yaml").write_text(LINEUP_YAML)
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    target = manuscript / "paper.md"
    target.write_bytes(FIXTURE.read_bytes())
    review, write = ReviewApp(), WriteApp()
    ctx = await build_context(
        tmp_path, ScriptedLLM(default=review_respond),
        manifests=[review.manifest(), write.manifest()], lineup="synthetic", parse_fn=parse,
        db_path=tmp_path / "test.db",
    )
    write.service(ctx).runner = FakeRunner()
    write.service(ctx).preflight = FakePreflight()
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            source = await ctx.sources.ingest_file(target)
            first = await launch(ctx, LaunchRequest(
                source_ids=[source.source_id], program_id="self_check"
            ))
            await ctx.runs.executor.wait(first.run_id)
            assert (await ctx.store.runs.get(first.run_id)).status == "completed"  # type: ignore[union-attr]
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:
                found = await client.get(f"{PREFIX}/reviews/{first.run_id}/weaknesses")
                assert found.status_code == 200, found.text
                weakness_id = found.json()[0]["event_id"]
                made = await client.post(f"{PREFIX}/sessions", json={
                    "workspace_path": str(manuscript), "active_file": "paper.md",
                    "origin_review_run_id": first.run_id,
                })
                assert made.status_code == 201, made.text
                session_id = made.json()["session_id"]
                handoff = {"session_id": session_id, "run_id": first.run_id,
                           "weakness_ids": [weakness_id]}
                preview = await client.post(f"{PREFIX}/from-review/preview", json=handoff)
                assert preview.status_code == 200, preview.text
                assert preview.json()["source_match"] is True
                assert weakness_id in preview.json()["task_prompt"]
                handoff["expected_file_sha256"] = preview.json()["active_file_sha256"]
                sent = await client.post(f"{PREFIX}/from-review", json=handoff)
                assert sent.status_code == 202, sent.text
                turn_id = sent.json()["turn_id"]
                async with asyncio.timeout(3):
                    while (
                        await client.get(f"{PREFIX}/turns/{turn_id}")
                    ).json()["status"] != "completed":
                        await asyncio.sleep(0.01)
                verified = await client.post(f"{PREFIX}/turns/{turn_id}/verify", json={})
                assert verified.status_code == 202, verified.text
                link = verified.json()
                assert link["turn_id"] == turn_id
                assert link["source_id"] != source.source_id
                await ctx.runs.executor.wait(link["review_run_id"])
                new_run = await ctx.store.runs.get(link["review_run_id"])
                assert new_run is not None and new_run.status == "completed"
                records = (await client.get(
                    f"{PREFIX}/sessions/{session_id}/verifications"
                )).json()
                assert records == [link]
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_confidential_review_blocks_cloud_agent_before_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    monkeypatch.setenv("PROTONEO_WRITE_ROOTS", str(tmp_path))
    (tmp_path / "lineups").mkdir()
    (tmp_path / "lineups" / "synthetic.yaml").write_text(LINEUP_YAML)
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    target = manuscript / "paper.md"
    target.write_bytes(FIXTURE.read_bytes())
    review, write = ReviewApp(), WriteApp()
    ctx = await build_context(
        tmp_path, ScriptedLLM(default=review_respond),
        manifests=[review.manifest(), write.manifest()], lineup="synthetic", parse_fn=parse,
        db_path=tmp_path / "test.db",
    )
    runner = FakeRunner()
    write.service(ctx).runner = runner
    fake_agent = tmp_path / "fake-agent"
    config = {"settings": [{"key": "chat", "value": {
        "target": "hosted", "model": "hosted/model",
    }}]}
    targets = {"targets": [{
        "target": {"id": "hosted", "url": "https://api.example/v1"},
        "runtime": {"kind": "http", "tier": "cloud"}, "tier": "cloud",
    }]}
    fake_agent.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        f"print({json.dumps(json.dumps(config))} if sys.argv[1] == 'config' "
        f"else {json.dumps(json.dumps(targets))})\n"
    )
    fake_agent.chmod(0o755)
    write.service(ctx).preflight = AgentPreflight(str(fake_agent))
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            source = await ctx.sources.ingest_file(target)
            first = await launch(ctx, LaunchRequest(
                source_ids=[source.source_id], program_id="self_check"
            ))
            await ctx.runs.executor.wait(first.run_id)
            assert (await ctx.runs.state(first.run_id)).spec.confidentiality == "confidential"
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test",
                headers={"Authorization": "Bearer t"},
            ) as client:
                created = await client.post(f"{PREFIX}/sessions", json={
                    "workspace_path": str(manuscript), "active_file": "paper.md",
                    "origin_review_run_id": first.run_id,
                })
                assert created.status_code == 201, created.text
                response = await client.post(f"{PREFIX}/turns", json={
                    "session_id": created.json()["session_id"], "task": "Revise",
                })
                assert response.status_code == 403, response.text
                assert response.headers["content-type"] == "application/problem+json"
                assert response.json()["type"] == "urn:protoneo:error:write-cloud-model"
                assert runner.calls == []
                turns = await client.get(
                    f"{PREFIX}/sessions/{created.json()['session_id']}/turns"
                )
                assert turns.json() == []
    finally:
        await ctx.close()
