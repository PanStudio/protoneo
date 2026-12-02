"""Live tests run real pipelines against the LLM gateway (rule 19).

Every test under tests/live/ is marked `live` and may open sockets. Gateway
tests need PROTONEO_LIVE=1 and LLM_BASE_URL. Write runs PanCode on its own route,
so its module supplies its separate PROTONEO_LIVE and executable skip gate.
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest

LIVE_DIR = Path(__file__).resolve().parent


def _live_enabled() -> bool:
    return os.environ.get("PROTONEO_LIVE") == "1" and bool(os.environ.get("LLM_BASE_URL"))


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip = pytest.mark.skip(reason="live tests need PROTONEO_LIVE=1 and LLM_BASE_URL")
    for item in items:
        if not item.path.is_relative_to(LIVE_DIR):
            continue
        item.add_marker(pytest.mark.live)
        item.add_marker(pytest.mark.enable_socket)
        if item.path.name == "test_write_live.py":
            continue
        if not _live_enabled():
            item.add_marker(skip)


def _models_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    return f"{base}/models" if base.endswith("/v1") else f"{base}/v1/models"


@pytest.fixture(scope="session")
def gateway_models() -> list[str]:
    """Model ids served by the gateway's /v1/models endpoint."""
    headers = {}
    if api_key := os.environ.get("LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {api_key}"
    response = httpx.get(_models_url(os.environ["LLM_BASE_URL"]), headers=headers, timeout=30.0)
    response.raise_for_status()
    return sorted(entry["id"] for entry in response.json()["data"])


@pytest.fixture(scope="session")
def live_inputs() -> Path:
    """Directory of real inputs, which stay outside the repo (rule 22)."""
    home = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser()
    inputs = home / "inputs"
    if not inputs.is_dir():
        pytest.skip(f"no live inputs directory at {inputs}")
    return inputs
