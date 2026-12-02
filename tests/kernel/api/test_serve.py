"""§17 bind rule: a non-loopback address without --allow-remote exits non-zero.
And the server freezes its startup heap, so full collections stay short, and
asks the CLI logins as it starts, so the first page does not wait on them."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import gc
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import uvicorn

from protoneo.api.serve import _serve, _server, is_loopback


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.10", "::"])
def test_serve_refuses_remote_bind_without_flag(host: str, tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "protoneo.cli", "serve", "--host", host],
        capture_output=True, text=True, timeout=60, cwd=tmp_path,
        env={"PATH": "", "PROTONEO_HOME": str(tmp_path)},
    )  # fmt: skip
    assert result.returncode == 2
    assert "refusing to bind non-loopback address" in result.stderr
    assert "--allow-remote" in result.stderr
    assert not (tmp_path / "token").exists()


def test_loopback_detection() -> None:
    assert is_loopback("127.0.0.1") and is_loopback("::1") and is_loopback("localhost")
    assert not is_loopback("0.0.0.0") and not is_loopback("example.org")


async def test_the_server_freezes_what_is_alive_once_it_has_started(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        raise AssertionError("no request is made")

    # A relative socket path stays inside AF_UNIX's 108-byte limit however deep tmp_path is.
    monkeypatch.chdir(tmp_path)
    config = uvicorn.Config(app, uds="s", lifespan="off", log_level="warning")
    server = _server(config)
    before = gc.get_freeze_count()
    serving = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(10):
            while not server.started:
                await asyncio.sleep(0.01)
        frozen = gc.get_freeze_count()
    finally:
        gc.unfreeze()
        server.should_exit = True
        await serving
    assert frozen > before


async def test_the_server_asks_the_cli_logins_and_models_before_any_page_does(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    asked: list[str] = []

    class Sdk:
        def __init__(self, name: str) -> None:
            self.name = name

        async def status(self, *, fresh: bool = False) -> SimpleNamespace:
            asked.append(self.name)
            return SimpleNamespace(logged_in=self.name == "claude")

        async def models(self) -> list[dict[str, Any]]:
            asked.append(f"{self.name} models")
            return []

    class Ctx:
        claude_sdk = Sdk("claude")

        async def close(self) -> None:
            pass

    class Server:
        async def serve(self) -> None:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(1):
                    while len(asked) < 2:
                        await asyncio.sleep(0)

    async def build_context(*_: Any, **__: Any) -> Ctx:
        return Ctx()

    monkeypatch.setenv("PROTONEO_HOME", str(tmp_path))
    monkeypatch.setattr("protoneo.api.serve.discover_manifests", lambda _: [])
    monkeypatch.setattr("protoneo.runtime.context.build_context", build_context)
    monkeypatch.setattr("protoneo.api.factory.create_app", lambda *_, **__: object())
    monkeypatch.setattr("protoneo.api.serve._server", lambda _: Server())
    await _serve(argparse.Namespace(app=[], lineup=None, host="127.0.0.1", port=1))
    assert sorted(asked) == ["claude", "claude models"]
