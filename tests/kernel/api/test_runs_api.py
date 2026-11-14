"""§16 with no app installed: sources, a generic run, its record, reports and export over HTTP."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from protoneo.api.factory import create_app
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.llm.types import LLMRequest
from protoneo.policy.generic import GenericPolicy
from protoneo.probes.report_types import ReportTemplate, SectionSpec
from protoneo.runtime.context import KernelContext, build_context
from protoneo.runtime.export import ExportResult
from protoneo.runtime.manifest import AppManifest
from protoneo.sources.parsers import parse

BASE = "http://127.0.0.1:5002"


class TextExporter:
    format = "txt"
    mime = "text/plain"

    async def export(
        self, ctx: KernelContext, run_id: str, *, report_id: str | None
    ) -> ExportResult:
        return ExportResult(f"{run_id}.txt", self.mime, f"run {run_id}".encode())


def _templates(ctx: KernelContext, spec: Any) -> list[ReportTemplate]:
    writer = {
        "participant_id": "writer", "kind": "ai", "role": "writer", "model": "local/w",
        "capabilities": ["write"], "tools": ["ledger.query"],
    }  # fmt: skip
    section = SectionSpec(section_id="summary", title="Summary", instructions="Summarize.")
    return [
        ReportTemplate.model_validate(
            {
                "template_id": f"brief:{spec.title}", "audience": "panel", "title": "Brief",
                "sections": [section.model_dump()], "writer": writer,
                "bindings": [{"field": "q1", "source": "decision", "ref": "q1"}],
            }
        )
    ]  # fmt: skip


def reporting_manifest() -> AppManifest:
    return AppManifest(
        name="reporting", display_name="Reporting", version="0.1.0", description="Test app",
        report_templates=_templates, exporters=[lambda ctx: TextExporter()],
    )  # fmt: skip


@pytest.fixture
async def bare(ctx: KernelContext) -> AsyncIterator[httpx.AsyncClient]:
    """The server with only the kernel: no app manifest at all."""
    app = create_app(ctx, [], legacy=False, cors_origins=[])
    async with app.router.lifespan_context(app):
        headers = {"Authorization": f"Bearer {app.state.token}"}
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE, headers=headers) as c:
            yield c


async def ready_source(api: httpx.AsyncClient, kit: Any) -> str:
    text = (kit.FIXTURES / "synthetic_proposal.md").read_text()
    made = await api.post("/api/v1/sources", json={"text": text, "title": "Proposal"})
    assert made.status_code == 202 and made.json()["status"] == "parsing"
    sid = str(made.json()["source_id"])

    async def ready() -> bool:
        return (await api.get(f"/api/v1/sources/{sid}")).json()["status"] == "ready"

    await kit.until(ready)
    return sid


async def finished_run(api: httpx.AsyncClient, kit: Any, spec: dict[str, Any]) -> str:
    made = await api.post("/api/v1/runs", json=spec)
    assert made.status_code == 201, made.text
    run_id = str(made.json()["run_id"])
    assert (await api.post(f"/api/v1/runs/{run_id}/start")).status_code == 202

    async def done() -> bool:
        return (await api.get(f"/api/v1/runs/{run_id}")).json()["status"] == "completed"

    await kit.until(done)
    return run_id


def _counting(reads: list[str], name: str, read: Any) -> Any:
    async def counted(*args: Any, **kwargs: Any) -> Any:
        reads.append(name)
        return await read(*args, **kwargs)

    return counted


async def test_generic_run_over_http_with_no_app(
    bare: httpx.AsyncClient, kit: Any, ctx: KernelContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid = await ready_source(bare, kit)
    spans = (await bare.get(f"/api/v1/sources/{sid}/spans", params={"from": 0, "to": 2})).json()
    assert [s["seq"] for s in spans["items"]] == [0, 1, 2] and spans["next_cursor"] is None
    run_id = await finished_run(bare, kit, kit.generic_spec(sid, max_concurrency=1))

    run = (await bare.get(f"/api/v1/runs/{run_id}")).json()
    assert run["app"] == "generic" and run["summary"]["turn_counts"] == {"accepted": 4}
    [decision] = run["summary"]["decisions"]
    assert (decision["criterion_id"], decision["value"]) == ("q1", 3)  # median of 2, 3, 4

    turns = (await bare.get(f"/api/v1/runs/{run_id}/turns")).json()["items"]
    turn = (await bare.get(f"/api/v1/runs/{run_id}/turns/{turns[0]['turn_id']}")).json()
    assert turn["prompt"] and turn["transcript"] and turn["output"]["events"]

    ledger = (await bare.get(f"/api/v1/runs/{run_id}/ledger", params={"kind": "stance"})).json()
    assert [e["value"] for e in ledger["items"]] == [2, 3, 4]
    assert all(e["valid"] and not e["open"] for e in ledger["items"])
    state = (await bare.get(f"/api/v1/runs/{run_id}/state", params={"as_of": 2})).json()
    assert state["as_of_seq"] == 2 and set(state["stances"]["q1"]) == {"p_a", "p_b"}
    assert state["cruxes"][0]["criterion_id"] == "q1"  # 2 vs 3 on a 1..4 scale
    # Each seat's own labels for the others: every other seat once, none for itself.
    seats = {p["participant_id"] for p in run["spec"]["participants"]}
    viewers = (await bare.get(f"/api/v1/runs/{run_id}/labels")).json()["viewers"]
    assert set(viewers) == seats
    for viewer, labels in viewers.items():
        assert set(labels.values()) == seats - {viewer}
        assert all(label.startswith("Panelist ") for label in labels)
    assert (await bare.get(f"/api/v1/runs/{run_id}/labels")).json()["viewers"] == viewers
    # The console is those five reads in one, reading the run, its steps and turns once.
    reads: list[str] = []
    with monkeypatch.context() as m:
        for name, gateway, method in (
            ("run", ctx.store.runs, "get"), ("steps", ctx.store.steps, "list_for_run"),
            ("turns", ctx.store.turns, "list_for_run"),
        ):  # fmt: skip
            m.setattr(gateway, method, _counting(reads, name, getattr(gateway, method)))
        console = (await bare.get(f"/api/v1/runs/{run_id}/console")).json()
    assert sorted(reads) == ["run", "steps", "turns"]
    assert console["run"] == run and console["turns"]["items"] == turns
    assert console["ledger"] == (await bare.get(f"/api/v1/runs/{run_id}/ledger")).json()
    assert console["state"] == (await bare.get(f"/api/v1/runs/{run_id}/state")).json()
    assert console["labels"]["viewers"] == viewers
    assert (await bare.get("/api/v1/runs/run_gone/console")).status_code == 404
    metrics = (await bare.get(f"/api/v1/runs/{run_id}/metrics")).json()
    assert metrics["usage"]["total"]["turns"] == 4

    exported = await bare.get(f"/api/v1/runs/{run_id}/export")
    record = json.loads(exported.content)
    assert exported.headers["content-type"] == "application/json"
    assert len(record["turns"]) == 4 and record["decisions"]["q1"]["value"] == 3
    unknown = await bare.get(f"/api/v1/runs/{run_id}/export", params={"format": "pdf"})
    assert unknown.status_code == 404 and unknown.json()["formats"] == ["json"]
    assert (await bare.get(f"/api/v1/runs/{run_id}/reports")).json()["items"] == []
    remark = await bare.post(f"/api/v1/runs/{run_id}/interventions", json={"text": "Check 3.1x"})
    assert remark.status_code == 409  # a finished run, and no human chair to speak
    no_template = await bare.post(f"/api/v1/runs/{run_id}/reports", json={"template_id": "x"})
    assert no_template.status_code == 404


async def test_run_create_rejects_unknown_apps_and_unready_sources(
    bare: httpx.AsyncClient, kit: Any
) -> None:
    spec = kit.generic_spec() | {"app": "nowhere"}
    response = await bare.post("/api/v1/runs", json=spec)
    assert response.status_code == 422
    assert "not registered" in response.json()["errors"][0]
    missing = await bare.post("/api/v1/runs", json=kit.generic_spec("src_missing"))
    assert missing.json()["errors"] == ["source 'src_missing' not found"]


async def test_live_runs_are_the_first_page_of_each_status(
    bare: httpx.AsyncClient, ctx: KernelContext, kit: Any
) -> None:
    made = [(await bare.post("/api/v1/runs", json=kit.generic_spec())).json() for _ in range(5)]
    statuses = ["awaiting_human", "running", "awaiting_human", "completed", "awaiting_human"]
    async with ctx.store.tx() as tx:
        for run, status in zip(made, statuses, strict=True):
            await ctx.store.runs.update_status(tx, run["run_id"], status)
    live = (await bare.get("/api/v1/runs/live", params={"limit": 2})).json()
    for key, status in (("waiting", "awaiting_human"), ("running", "running")):
        page = (await bare.get("/api/v1/runs", params={"status": status, "limit": 2})).json()
        assert live[key] == page
    assert len(live["waiting"]["items"]) == 2 and live["waiting"]["next_cursor"] is not None
    assert live["running"]["next_cursor"] is None
    rest = await bare.get(
        "/api/v1/runs",
        params={"status": "awaiting_human", "cursor": live["waiting"]["next_cursor"]},
    )
    assert [r["run_id"] for r in rest.json()["items"]] == [made[0]["run_id"]]


async def test_reports_build_edit_and_app_exporters(ctx: KernelContext, kit: Any) -> None:
    app: FastAPI = create_app(ctx, [reporting_manifest()], legacy=False, cors_origins=[])
    headers = {"Authorization": f"Bearer {app.state.token}"}
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=BASE, headers=headers
        ) as api,
    ):
        sid = await ready_source(api, kit)
        spec = kit.generic_spec(sid) | {"app": "reporting", "title": "t1"}
        run_id = await finished_run(api, kit, spec)
        seen: list[str] = []
        ctx.events.add_listener(lambda row: seen.append(row.type))
        build = await api.post(f"/api/v1/runs/{run_id}/reports", json={"template_id": "brief:t1"})
        assert build.status_code == 202 and build.json()["previous_report_id"] is None

        async def built() -> bool:
            items = (await api.get(f"/api/v1/runs/{run_id}/reports")).json()["items"]
            return bool(items) and items[0]["status"] == "completed"

        await kit.until(built)
        assert seen == ["report_section_done", "report_completed"]  # published live
        [report] = (await api.get(f"/api/v1/runs/{run_id}/reports")).json()["items"]
        url = f"/api/v1/runs/{run_id}/reports/{report['report_id']}"
        edit = {"structured": {"q1": {"value": 4}}, "sections": {"summary": "Mine."}}
        edited = (await api.put(url, json=edit)).json()
        assert edited["revision"] == report["revision"] + 1
        assert edited["protected_fields"] == ["q1", "sections.summary"]
        stale = await api.put(url, json=edit)
        assert stale.status_code == 409 and stale.json()["latest"] == edited["report_id"]

        text = await api.get(f"/api/v1/runs/{run_id}/export", params={"format": "txt"})
        assert text.content == f"run {run_id}".encode()
        with_report = await api.get(
            f"/api/v1/runs/{run_id}/export", params={"report_id": edited["report_id"]}
        )
        assert json.loads(with_report.content)["report"]["revision"] == edited["revision"]


def _two_sections(ctx: KernelContext, spec: Any) -> list[ReportTemplate]:
    [template] = _templates(ctx, spec)
    second = SectionSpec(section_id="detail", title="Detail", instructions="Write the DETAIL.")
    return [template.model_copy(update={"sections": [*template.sections, second]})]


@asynccontextmanager
async def _served(ctx: KernelContext, manifest: AppManifest) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(ctx, [manifest], legacy=False, cors_origins=[])
    headers = {"Authorization": f"Bearer {app.state.token}"}
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=BASE, headers=headers
        ) as api,
    ):
        yield api


async def test_a_build_cut_off_by_a_stop_is_marked_interrupted_on_start(
    isolated_env: Path, kit: Any
) -> None:
    def detail(req: LLMRequest) -> bool:
        return (
            req.tags.get("kind") == "write"
            and "DETAIL" in req.messages[-1].content
            and not kit.write_sections(req)
        )

    # The turn that writes both sections fails, so each is written alone and the
    # summary commits while the detail waits.
    both = Rule(when=lambda req: bool(kit.write_sections(req)), content="not json")
    gated = kit.Gated(ScriptedLLM([both], default=kit.respond), detail)
    ctx = await build_context(
        isolated_env, gated, policies={"generic": GenericPolicy()}, parse_fn=parse
    )
    manifest = AppManifest(
        name="reporting", display_name="Reporting", version="0.1.0", description="Test app",
        report_templates=_two_sections,
    )  # fmt: skip
    try:
        async with _served(ctx, manifest) as api:
            sid = await ready_source(api, kit)
            spec = kit.generic_spec(sid) | {"app": "reporting", "title": "t1"}
            run_id = await finished_run(api, kit, spec)
            await api.post(f"/api/v1/runs/{run_id}/reports", json={"template_id": "brief:t1"})

            async def summary_committed() -> bool:
                items = (await api.get(f"/api/v1/runs/{run_id}/reports")).json()["items"]
                return gated.waiting == 1 and len(items) == 1

            await kit.until(summary_committed)
            [report] = (await api.get(f"/api/v1/runs/{run_id}/reports")).json()["items"]
            assert report["status"] == "building"
        # The lifespan closed (a server stop) with the second section unwritten.
        async with _served(ctx, manifest) as api:
            [report] = (await api.get(f"/api/v1/runs/{run_id}/reports")).json()["items"]
            assert report["status"] == "failed" and report["error"] == "interrupted"
            assert [s["section_id"] for s in report["sections"]] == ["summary"]
    finally:
        await ctx.close()
