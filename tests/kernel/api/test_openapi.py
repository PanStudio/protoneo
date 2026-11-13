"""§16: the OpenAPI document lists every implemented route; §17: settings never leak secrets."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

import protoneo.llm.settings as llm_settings
from protoneo.api.v1.settings import MASK

IMPLEMENTED = {
    ("get", "/health"), ("get", "/apps"),
    ("get", "/settings"), ("put", "/settings"),
    ("get", "/models"), ("post", "/models/discover"),
    ("get", "/providers"), ("post", "/providers/{name}/logout"),
    ("post", "/providers/login"), ("post", "/providers/{name}/callback"),
    ("get", "/providers/{name}/login-status"), ("get", "/lineups"),
    ("post", "/settings/vlm/test"),
    ("post", "/sources"), ("get", "/sources"), ("get", "/sources/{id}"),
    ("get", "/sources/{id}/spans"), ("get", "/sources/{id}/search"),
    ("get", "/sources/{id}/file"), ("get", "/sources/{id}/markdown"),
    ("get", "/sources/{id}/files"),
    ("post", "/runs"), ("get", "/runs"), ("get", "/runs/{id}"),
    ("post", "/runs/{id}/start"), ("post", "/runs/{id}/pause"),
    ("post", "/runs/{id}/resume"), ("post", "/runs/{id}/cancel"),
    ("get", "/runs/{id}/turns"), ("get", "/runs/{id}/turns/{turn_id}"),
    ("post", "/runs/{id}/turns/{turn_id}/response"), ("post", "/runs/{id}/interventions"),
    ("get", "/runs/{id}/ledger"), ("get", "/runs/{id}/state"),
    ("get", "/runs/{id}/labels"), ("get", "/runs/{id}/metrics"),
    ("post", "/runs/{id}/reports"), ("get", "/runs/{id}/reports"),
    ("get", "/runs/{id}/reports/{report_id}"), ("put", "/runs/{id}/reports/{report_id}"),
    ("get", "/runs/{id}/export"), ("get", "/runs/{id}/events"),
}  # fmt: skip


async def test_openapi_lists_every_implemented_route(api: httpx.AsyncClient) -> None:
    doc = (await api.get("/api/v1/openapi.json")).json()
    found = {
        (method, path.removeprefix("/api/v1"))
        for path, ops in doc["paths"].items()
        for method in ops
    }
    assert IMPLEMENTED <= found, sorted(IMPLEMENTED - found)
    assert doc["paths"]["/api/v1/runs/{id}/events"]["get"]["x-websocket"] is True


async def test_settings_mask_secrets_and_ignore_echoed_masks(
    app: FastAPI, api: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm_settings, "_SETTINGS_DIR", tmp_path)
    monkeypatch.setattr(llm_settings, "_SETTINGS_FILE", tmp_path / "settings.json")
    secret = {"api_key": "sk-live-123", "reasoning_effort": "low"}
    put = await api.put("/api/v1/settings", json={"active_model_options": {"x": secret}})
    assert put.json()["active_model_options"]["x"] == {"api_key": MASK, "reasoning_effort": "low"}
    got = (await api.get("/api/v1/settings")).json()
    assert "sk-live-123" not in json.dumps(got)
    await api.put("/api/v1/settings", json=got)  # the UI saves what it was shown
    stored = json.loads((tmp_path / "settings.json").read_text())
    assert stored["active_model_options"]["x"]["api_key"] == "sk-live-123"
