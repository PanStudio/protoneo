"""Settings UI routes: subscription login, lineups, the VLM check and degraded health."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

import protoneo.llm.gateway_codex as gateway_codex
import protoneo.llm.settings as llm_settings
from protoneo.api.factory import create_app
from protoneo.core.errors import ValidationFailed
from protoneo.llm import gateway_discovery
from protoneo.llm.lineup import Lineup
from protoneo.llm.testing import ScriptedLLM
from protoneo.policy.generic import GenericPolicy
from protoneo.runtime.context import KernelContext, build_context

BASE = "http://127.0.0.1:5002"
NO_LISTENER = pytest.mark.filterwarnings("ignore:A test tried to use socket")
LINEUP = """
name: {name}
nodes: {{lab: {{resident_models: 1}}, openai: {{resident_models: 8}}}}
models:
  local: {{route: lab/m, node: lab, family: qwen, context_window: 8192}}
  gpt: {{route: codex/gpt-5.4, node: openai, family: gpt, context_window: 272000}}
roles: {{panel: {{technical: local}}, synthesizer: gpt}}
"""


def _write_lineup(home: Path, name: str, text: str | None = None) -> None:
    (home / "lineups").mkdir(exist_ok=True)
    (home / "lineups" / f"{name}.yaml").write_text(text or LINEUP.format(name=name))


async def _client(ctx: KernelContext) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(ctx, [], legacy=False, cors_origins=[])
    async with app.router.lifespan_context(app):
        headers = {"Authorization": f"Bearer {app.state.token}"}
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE, headers=headers) as c:
            yield c


@pytest.fixture
async def api(
    isolated_env: Path, codex: Any, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    """A server whose outbound HTTP (token endpoint, VLM endpoint) is a mock."""
    monkeypatch.setattr(llm_settings, "_SETTINGS_DIR", isolated_env)
    monkeypatch.setattr(llm_settings, "_SETTINGS_FILE", isolated_env / "settings.json")
    monkeypatch.setattr(gateway_codex, "load_codex_cli_models", list)

    def outbound(request: httpx.Request) -> httpx.Response:
        if request.url.host == "auth.openai.com":
            return httpx.Response(200, json=codex.token_response())
        body = json.loads(request.content)
        return httpx.Response(200, json={
            "model": body["model"], "choices": [{"message": {"content": "Two bars, 20 and 40."}}],
        })  # fmt: skip

    ctx = await build_context(
        isolated_env, ScriptedLLM(), policies={"generic": GenericPolicy()},
        http_transport=httpx.MockTransport(outbound),
    )  # fmt: skip
    try:
        async for client in _client(ctx):
            yield client
    finally:
        await ctx.close()


@NO_LISTENER
async def test_subscription_login_paste_flow_status_models_and_logout(
    api: httpx.AsyncClient, isolated_env: Path
) -> None:
    started = await api.post("/api/v1/providers/login", json={"provider": "openai_codex"})
    assert started.status_code == 200, started.text
    flow = started.json()
    assert flow["mode"] == "paste"
    query = parse_qs(urlparse(flow["authorize_url"]).query)
    assert query["client_id"] == ["app_EMoamEEZ73f0CkXaXp7hrann"]
    status_url = f"/api/v1/providers/openai_codex/login-status?flow_id={flow['flow_id']}"
    assert (await api.get(status_url)).json()["state"] == "pending"

    wrong = await api.post("/api/v1/providers/openai_codex/callback",
                           json={"flow_id": flow["flow_id"], "code_or_url": "c#bad"})  # fmt: skip
    assert wrong.status_code == 400
    assert wrong.json()["type"] == "urn:protoneo:error:login-failed"

    flow = (await api.post("/api/v1/providers/login", json={"provider": "openai_codex"})).json()
    state = parse_qs(urlparse(flow["authorize_url"]).query)["state"][0]
    redirect = f"http://localhost:1455/auth/callback?code=abc&state={state}"
    done = await api.post("/api/v1/providers/openai_codex/callback",
                          json={"flow_id": flow["flow_id"], "code_or_url": redirect})  # fmt: skip
    assert done.json()["state"] == "complete" and done.json()["status"]["logged_in"]

    providers = (await api.get("/api/v1/providers")).json()
    mine = next(p for p in providers["subscriptions"] if p["provider"] == "openai_codex")
    assert mine["logged_in"] and mine["plan"] == "pro"
    assert "refresh-0" not in json.dumps(providers) and "access" not in mine
    models = (await api.get("/api/v1/models")).json()["subscription_models"]
    assert {"route": "codex/gpt-5.4", "locality": "cloud", "logged_in": True}.items() <= next(
        m for m in models if m["route"] == "codex/gpt-5.4"
    ).items()

    out = await api.post("/api/v1/providers/openai_codex/logout")
    assert out.json() == {"provider": "openai_codex", "logged_in": False}
    assert not (isolated_env / "auth" / "openai_codex.json").exists()
    missing = await api.get("/api/v1/providers/openai_codex/login-status?flow_id=nope")
    assert missing.status_code == 404
    unknown = await api.post("/api/v1/providers/login", json={"provider": "anthropic"})
    assert unknown.status_code == 404


async def test_lineups_lists_files_with_roles_and_errors(
    api: httpx.AsyncClient, isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_lineup(isolated_env, "lab")
    _write_lineup(isolated_env, "broken", "name: broken\nnodes: {}\n")
    items = (await api.get("/api/v1/lineups")).json()["items"]
    broken, lab = items
    assert broken["name"] == "broken" and not broken["valid"] and broken["error"]
    assert lab["valid"] and not lab["active"]
    assert {r["role"]: (r["route"], r["context_window"]) for r in lab["roles"]} == {
        "panel.technical": ("lab/m", 8192), "synthesizer": ("codex/gpt-5.4", 272000)
    }

    # A file is parsed again only once it changes.
    parsed: list[str] = []
    load = Lineup.load

    def counted(name: str | None = None, **kw: Any) -> Lineup:
        parsed.append(str(name))
        return load(name, **kw)

    monkeypatch.setattr(Lineup, "load", counted)
    assert (await api.get("/api/v1/lineups")).json()["items"] == items
    _write_lineup(isolated_env, "broken")
    fixed, again = (await api.get("/api/v1/lineups")).json()["items"]
    assert (parsed, fixed["valid"], again) == (["broken"], True, lab)


async def test_settings_binds_roles_saves_with_a_bak_and_switches_without_restart(
    api: httpx.AsyncClient, isolated_env: Path
) -> None:
    _write_lineup(isolated_env, "lab")
    folder = isolated_env / "lineups"
    body = {"roles": {"synthesizer": {"route": "lab/m", "thinking": True},
                      "panel.skeptic": {"route": "lab/other", "thinking": False}}}  # fmt: skip
    saved = await api.put("/api/v1/lineups/lab", json=body)
    assert saved.status_code == 200, saved.text
    roles = {r["role"]: (r["route"], r["thinking"], r["node"]) for r in saved.json()["roles"]}
    assert roles == {
        "panel.technical": ("lab/m", False, "lab"),
        "synthesizer": ("lab/m", True, "lab"),
        "panel.skeptic": ("lab/other", False, "lab"),
    }
    [bak] = folder.glob("lab.*.yaml.bak")
    assert "codex/gpt-5.4" in bak.read_text() and "lab/other" in (folder / "lab.yaml").read_text()
    with_order = (folder / "lab.yaml").read_text() + "phase_order: [panel, synthesize]\n"
    (folder / "lab.yaml").write_text(with_order)
    [lab] = (await api.get("/api/v1/lineups")).json()["items"]
    assert any("phase 'panel' uses 2 models on node 'lab'" in w for w in lab["warnings"])

    # Save as a new name and make it active: the next run reads it, no restart.
    copy = {"base": "lab", "roles": {"synthesizer": {"route": "codex/gpt-5.4"}}, "activate": True}
    made = await api.put("/api/v1/lineups/lab-cloud", json=copy)
    assert made.status_code == 200 and made.json()["active"], made.text
    assert (folder / ".active").read_text().strip() == "lab-cloud"
    assert not list(folder.glob("lab-cloud.*.bak"))
    names = {i["name"]: i["active"] for i in (await api.get("/api/v1/lineups")).json()["items"]}
    assert names == {"lab": False, "lab-cloud": True}
    back = await api.post("/api/v1/lineups/lab/activate")
    assert back.json()["active"] and (folder / ".active").read_text().strip() == "lab"

    bad = await api.put("/api/v1/lineups/x", json={"base": "lab", "roles": {
        "synthesizer": {"route": "copilot/gpt-6"}}})  # fmt: skip
    assert bad.status_code == 422 and "no longer supported" in bad.text
    assert not (folder / "x.yaml").exists()


async def test_readiness_is_health_lineups_and_sign_ins_in_one_read(
    api: httpx.AsyncClient, isolated_env: Path
) -> None:
    _write_lineup(isolated_env, "lab")
    shell = (await api.get("/api/v1/readiness")).json()
    assert shell["health"] == (await api.get("/api/v1/health")).json()
    assert shell["lineups"] == (await api.get("/api/v1/lineups")).json()
    assert shell["providers"] == (await api.get("/api/v1/providers")).json()
    assert [lineup["name"] for lineup in shell["lineups"]["items"]] == ["lab"]


async def test_vlm_test_describes_the_chart(api: httpx.AsyncClient) -> None:
    missing = await api.post("/api/v1/settings/vlm/test", json={})
    assert missing.status_code == 422
    result = await api.post(
        "/api/v1/settings/vlm/test", json={"url": "http://vlm.lan/v1", "model": "edge/vl"}
    )
    body = result.json()
    assert body["ok"] and body["description"] == "Two bars, 20 and 40." and not body["error"]


async def test_serve_starts_degraded_when_the_lineup_does_not_match(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_lineup(isolated_env, "lab")
    monkeypatch.setenv("LLM_BASE_URL", "http://gateway.lan:4000/v1")

    async def listing(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {}  # the gateway serves none of the lineup's routes

    monkeypatch.setattr(gateway_discovery, "fetch_model_info", listing)
    with pytest.raises(ValidationFailed):
        await build_context(isolated_env, lineup="lab")
    ctx = await build_context(isolated_env, lineup="lab", degraded_ok=True)
    try:
        assert ctx.lineup is not None
        async for client in _client(ctx):
            health = (await client.get("/api/v1/health")).json()
            assert health["status"] == "degraded"
            assert health["gateway"]["state"] == "degraded"
            assert any("lab/m" in e for e in health["gateway"]["errors"])
            assert not any("codex/" in e for e in health["gateway"]["errors"])
    finally:
        await ctx.close()


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
async def test_serve_starts_when_the_gateway_is_unreachable(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_BASE_URL", "http://gateway.lan:4000/v1")
    ctx = await build_context(isolated_env, degraded_ok=True)
    try:
        async for client in _client(ctx):
            gateway = (await client.get("/api/v1/health")).json()["gateway"]
            assert gateway["state"] == "unavailable" and "unreachable" in gateway["detail"]
    finally:
        await ctx.close()
