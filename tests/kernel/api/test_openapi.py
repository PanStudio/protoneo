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
    ("post", "/sources"), ("get", "/sources"), ("get", "/sources/{source_id}"),
    ("get", "/sources/{source_id}/spans"), ("get", "/sources/{source_id}/search"),
    ("get", "/sources/{source_id}/file"), ("get", "/sources/{source_id}/markdown"),
    ("get", "/sources/{source_id}/files"),
    ("post", "/runs"), ("get", "/runs"), ("get", "/runs/{run_id}"),
    ("post", "/runs/{run_id}/start"), ("post", "/runs/{run_id}/pause"),
    ("post", "/runs/{run_id}/resume"), ("post", "/runs/{run_id}/cancel"),
    ("get", "/runs/{run_id}/turns"), ("get", "/runs/{run_id}/turns/{turn_id}"),
    ("get", "/runs/{run_id}/ledger"), ("get", "/runs/{run_id}/state"),
    ("get", "/runs/{run_id}/metrics"),
    ("post", "/runs/{run_id}/reports"), ("get", "/runs/{run_id}/reports"),
    ("get", "/runs/{run_id}/reports/{report_id}"), ("put", "/runs/{run_id}/reports/{report_id}"),
    ("get", "/runs/{run_id}/export"), ("get", "/runs/{run_id}/events"),
}  # fmt: skip


async def test_openapi_lists_every_implemented_route(api: httpx.AsyncClient) -> None:
    doc = (await api.get("/api/v1/openapi.json")).json()
    found = {
        (method, path.removeprefix("/api/v1"))
        for path, ops in doc["paths"].items()
        for method in ops
    }
    assert IMPLEMENTED <= found, sorted(IMPLEMENTED - found)
    assert doc["paths"]["/api/v1/runs/{run_id}/events"]["get"]["x-websocket"] is True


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
