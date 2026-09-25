"""§17 bind rule: a non-loopback address without --allow-remote exits non-zero."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from protoneo.api.serve import is_loopback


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
