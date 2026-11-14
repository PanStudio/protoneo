"""§17 bind rule: a non-loopback address without --allow-remote exits non-zero.
And the server freezes its startup heap, so full collections stay short."""

from __future__ import annotations

import asyncio
import gc
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from protoneo.api.serve import _server, is_loopback


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.10", "::"])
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


async def test_the_server_freezes_what_is_alive_once_it_has_started(tmp_path: Path) -> None:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        raise AssertionError("no request is made")

    sock = str(tmp_path / "s")
    config = uvicorn.Config(app, uds=sock, lifespan="off", log_level="warning")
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
