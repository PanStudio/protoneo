"""The review app on the kernel server: manifest, program store and casting preview."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from apps.review.manifest import ReviewApp
from apps.review.programs import Program, builtin_program_ids
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context
from tests.apps.review.conftest import LINEUP_YAML

BASE = "http://127.0.0.1:5002"
PREFIX = "/api/v1/apps/review"
BUILTINS = ["adaptive_venue", "advisor_feedback", "course_assignment", "measurement_venue",
            "proposal_panel", "self_check"]  # fmt: skip


async def _client(home: Path, lineup: str | None) -> AsyncIterator[httpx.AsyncClient]:
    ctx = await build_context(
        home, ScriptedLLM(), manifests=[ReviewApp().manifest()], lineup=lineup
    )
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            headers = {"Authorization": "Bearer t"}
            async with httpx.AsyncClient(
                transport=transport, base_url=BASE, headers=headers
            ) as client:
                yield client
    finally:
        await ctx.close()


@pytest.fixture
async def client(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    async for c in _client(lineup_home, "synthetic"):
        yield c


def test_five_builtin_programs() -> None:
    assert builtin_program_ids() == BUILTINS


async def test_apps_lists_review(client: httpx.AsyncClient) -> None:
    apps = (await client.get("/api/v1/apps")).json()
    review = next(a for a in apps["items"] if a["name"] == "review")
    assert review["ui"] == {"route_prefix": "/review", "nav_label": "Review", "icon": "document"}


async def test_builtins_are_read_only_and_clones_are_editable(
    client: httpx.AsyncClient,
) -> None:
    listed = (await client.get(f"{PREFIX}/programs")).json()
    assert [p["program_id"] for p in listed] == BUILTINS
    assert {p["source"] for p in listed} == {"built_in"}

    venue = (await client.get(f"{PREFIX}/programs/adaptive_venue")).json()
    assert (await client.put(f"{PREFIX}/programs/adaptive_venue", json=venue)).status_code == 409

    made = await client.post(
        f"{PREFIX}/programs/adaptive_venue/clone", json={"program_id": "lab_venue"}
    )
    assert made.status_code == 201, made.text
    assert made.json()["source"] == "custom"
    edited = {**made.json(), "name": "Lab venue", "min_model_families": 3}
    put = await client.put(f"{PREFIX}/programs/lab_venue", json=edited)
    assert put.status_code == 200, put.text
    got = (await client.get(f"{PREFIX}/programs/lab_venue")).json()
    assert (got["name"], got["min_model_families"]) == ("Lab venue", 3)
    again = await client.post(f"{PREFIX}/programs", json=got)
    assert again.status_code == 409


async def test_program_reads_validate_each_program_once(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await client.post(f"{PREFIX}/programs/adaptive_venue/clone", json={"program_id": "mine"})
    first = (await client.get(f"{PREFIX}/programs")).json()
    validated: list[object] = []
    real = Program.model_validate

    def counted(data: object, **kw: Any) -> Program:
        validated.append(data)
        return real(data, **kw)

    monkeypatch.setattr(Program, "model_validate", counted)
    assert (await client.get(f"{PREFIX}/programs")).json() == first
    assert (await client.get(f"{PREFIX}/programs/mine")).json() == first[-1]
    assert validated == []


async def test_custom_program_is_validated_like_a_builtin(client: httpx.AsyncClient) -> None:
    body: dict[str, Any] = (await client.get(f"{PREFIX}/programs/adaptive_venue")).json()
    body["program_id"] = "no_judge"
    body["criteria"][0]["decision_rule"] = "chair"
    body["panel"] = body["panel"][:4]
    body["protocol"]["params"]["phases"] = body["protocol"]["params"]["phases"][:2]
    bad = await client.post(f"{PREFIX}/programs", json=body)
    assert bad.status_code == 422
    assert "decision_rule 'chair' but no role" in bad.text


async def test_casting_preview_warns_on_family_shortfall(client: httpx.AsyncClient) -> None:
    venue = (await client.get(f"{PREFIX}/programs/adaptive_venue")).json()
    await client.post(
        f"{PREFIX}/programs", json={**venue, "program_id": "diverse", "min_model_families": 4}
    )
    plain = (await client.get(f"{PREFIX}/programs/adaptive_venue/casting")).json()
    assert plain["warnings"] == []
    assert plain["panel_families"] == ["fam_a", "fam_b", "fam_c"]
    seat = next(s for s in plain["seats"] if s["role_id"] == "synthesizer")
    assert (seat["route"], seat["node"], seat["thinking"]) == ("dyn/big-model", "dyn", True)
    strict = (await client.get(f"{PREFIX}/programs/diverse/casting")).json()
    assert strict["warnings"] and "at least 4" in strict["warnings"][0]


async def test_casting_names_who_works_after_the_panel(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The report writer and the judge read the submission too; a launch that lists
    # only the panel tells you the paper stays local when it doesn't.
    judged = LINEUP_YAML.replace("  report_writer: big\n", "  report_writer: big\n  judge: mid\n")
    judged = judged.replace("synthesize, report]", "synthesize, report, judge]")
    (lineup_home / "lineups" / "synthetic.yaml").write_text(judged, encoding="utf-8")
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    async for c in _client(lineup_home, "synthetic"):
        venue = (await c.get(f"{PREFIX}/programs/adaptive_venue")).json()
        reports = ["author_report", "reviewer_report"]
        await c.post(f"{PREFIX}/programs", json={**venue, "program_id": "pc", "reports": reports})

        async def after(role: str, c: httpx.AsyncClient = c) -> list[tuple[str, str]]:
            got = await c.get(f"{PREFIX}/programs/pc/casting", params={"role": role})
            return [(s["role_id"], s["route"]) for s in got.json()["after"]]

        writer = ("report_writer", "dyn/big-model")
        assert await after("reviewer") == [writer, ("judge", "edge/mid-model")]
        assert await after("author") == [writer]
        plain = (await c.get(f"{PREFIX}/programs/adaptive_venue/casting")).json()
        assert [s["role_id"] for s in plain["after"]] == ["report_writer"]
        assert "report_writer" not in [s["role_id"] for s in plain["seats"]]


async def test_casting_without_lineup_is_a_conflict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    monkeypatch.delenv("PROTONEO_LINEUP", raising=False)
    async for c in _client(tmp_path, None):
        got = await c.get(f"{PREFIX}/programs/adaptive_venue/casting")
        assert got.status_code == 409
        assert "lineup" in got.json()["detail"]
