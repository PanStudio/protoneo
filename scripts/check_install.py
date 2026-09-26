#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Install release artifacts in empty environments and smoke-test away from the checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], cwd: Path, env: dict[str, str]) -> None:
    subprocess.run(command, cwd=cwd, env=env, check=True)


def smoke(
    uv: Path, executable: Path, cwd: Path, env: dict[str, str], *, tool: Path | None = None
) -> None:
    python = executable.resolve().parent / ("python.exe" if os.name == "nt" else "python")
    command = (
        [
            str(uv),
            "tool",
            "run",
            "--offline",
            "--python",
            str(python),
            "--from",
            str(tool),
            "protoneo",
        ]
        if tool
        else [str(uv), "run", "--no-project", "--python", str(python), str(executable)]
    )
    env = {**env, "PATH": ""}
    result = subprocess.run(
        [*command, "openapi"],
        cwd=cwd,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if result.returncode:
        raise RuntimeError(f"installed OpenAPI command failed: {result.stderr}")
    assert json.loads(result.stdout)["openapi"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (cwd / "server.log").open("w+") as log:
        process = subprocess.Popen(
            [*command, "serve", "--port", str(port)],
            cwd=cwd,
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            deadline = time.monotonic() + 90
            while True:
                if process.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(f"server exited: {log.read()}")
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
                        html = response.read().decode()
                        assert response.status == 200 and "<html" in html
                    assets = re.findall(r'(?:src|href)="(/assets/[^" ]+)"', html)
                    assert assets, "installed HTML references no compiled assets"
                    for asset in assets:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{port}{asset}", timeout=5
                        ) as response:
                            assert response.status == 200 and response.read()
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        log.seek(0)
                        raise RuntimeError(f"server startup timed out: {log.read()}") from None
                    time.sleep(0.2)
        finally:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError("server did not stop within 15 seconds") from None
        # uv translates a child's signal exit into the conventional 128 + signal.
        assert process.returncode in (0, -signal.SIGTERM, 128 + signal.SIGTERM), process.returncode
        log.seek(0)
        assert "Application shutdown complete." in log.read(), "server did not shut down gracefully"


def state_snapshot(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in root.rglob("*"):
        if path.is_file():
            with path.open("rb") as stream:
                files[str(path.relative_to(root))] = hashlib.file_digest(
                    stream, "sha256"
                ).hexdigest()
    assert "data/protoneo.db" in files, "server created no database"
    assert "token" in files, "server created no authentication state"
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--temp-dir", type=Path, default=None)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    artifacts = sorted(args.dist.resolve().glob("protoneo-*"))
    assert len([p for p in artifacts if p.suffix == ".whl"]) == 1
    assert len([p for p in artifacts if p.name.endswith(".tar.gz")]) == 1
    with tempfile.TemporaryDirectory(prefix="protoneo-install-", dir=args.temp_dir) as temporary:
        base = Path(temporary)
        env = dict(os.environ)
        for key in list(env):
            if key.startswith(("PROTONEO_", "LLM_")) or key in ("PYTHONPATH", "VIRTUAL_ENV"):
                env.pop(key)
        # Runtime and sdist builds must work without Node or repository imports.
        env["PATH"] = "/usr/bin:/bin"
        env["TMPDIR"] = str(base)
        env["XDG_CONFIG_HOME"] = str(base / "config")
        uv = Path(shutil.which("uv") or "uv").resolve()
        for index, artifact in enumerate(artifacts):
            work = base / str(index)
            work.mkdir()
            venv = work / "venv"
            run([str(uv), "venv", "--python", "3.12", str(venv)], work, env)
            python = venv / "bin/python"
            run([str(uv), "pip", "install", "--python", str(python), str(artifact)], work, env)
            run([str(uv), "pip", "check", "--python", str(python)], work, env)
            run(
                [
                    str(uv),
                    "run",
                    "--no-project",
                    "--python",
                    str(python),
                    "python",
                    "-c",
                    "import importlib.util; assert importlib.util.find_spec('pip') is None",
                ],
                work,
                env,
            )
            env["PROTONEO_HOME"] = str(work / "data")
            smoke(uv, venv / "bin/protoneo", work, env)
            before_uninstall = state_snapshot(work / "data")
            run([str(uv), "pip", "uninstall", "--python", str(python), "protoneo"], work, env)
            assert not (venv / "bin/protoneo").exists()
            assert state_snapshot(work / "data") == before_uninstall, "uninstall changed user state"
            shutil.rmtree(venv)
        work = base / "tool"
        work.mkdir()
        env["UV_TOOL_DIR"] = str(work / "tools")
        env["UV_TOOL_BIN_DIR"] = str(work / "bin")
        env["PROTONEO_HOME"] = str(work / "data")
        wheel = next(p for p in artifacts if p.suffix == ".whl")
        run([str(uv), "tool", "install", "--python", "3.12", str(wheel)], work, env)
        smoke(uv, work / "bin/protoneo", work, env, tool=wheel)
        before_uninstall = state_snapshot(work / "data")
        run([str(uv), "tool", "uninstall", "protoneo"], work, env)
        assert not (work / "bin/protoneo").exists()
        assert state_snapshot(work / "data") == before_uninstall
    print("Wheel, sdist, uv environment and uv tool installation/startup/uninstall checks passed")


if __name__ == "__main__":
    main()
