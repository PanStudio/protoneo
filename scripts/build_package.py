#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Build and validate release artifacts from a clean UI build.

uv provisions the frontend toolchain in an isolated script environment. The wheel
contains the compiled frontend, so installing ProtoNeo does not require Node.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"


def run(*command: str) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(
        command,
        cwd=ROOT,
        check=True,
        env={key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"},
    )


def version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        python_version = tomllib.load(stream)["project"]["version"]
    return str(python_version)


def validate(out_dir: Path, version: str) -> None:
    wheels = list(out_dir.glob(f"protoneo-{version}-*.whl"))
    sdists = list(out_dir.glob(f"protoneo-{version}.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise RuntimeError(f"expected one wheel and one sdist in {out_dir}")

    required_wheel = {
        "protoneo/static/index.html",
        "apps/review/manifest.py",
        "apps/write/manifest.py",
        "protoneo/store/migrations/0001_kernel.sql",
        "apps/review/migrations/0001_review.sql",
        "apps/review/programs/builtins/self_check.yaml",
        "apps/review/policy/prompts/shared.md",
        "apps/write/migrations/0001_write.sql",
    }
    for package in ("protoneo", "apps"):
        for path in (ROOT / package).rglob("*"):
            if path.is_file() and path.suffix in {".sql", ".yaml", ".yml", ".md", ".json"}:
                required_wheel.add(path.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(wheels[0]) as archive:
        names = set(archive.namelist())
        missing = sorted(required_wheel - names)
        if missing:
            raise RuntimeError(f"wheel is missing runtime assets: {', '.join(missing)}")
        if not any(name.startswith("protoneo/static/assets/") for name in names):
            raise RuntimeError("wheel contains no compiled frontend assets")

    prefix = f"protoneo-{version}/"
    with tarfile.open(sdists[0]) as archive:
        names = set(archive.getnames())
        required_sdist = {prefix + name for name in required_wheel}
        # The sdist keeps the frontend at ui/dist; the wheel relocates it.
        required_sdist.remove(prefix + "protoneo/static/index.html")
        required_sdist.add(prefix + "ui/dist/index.html")
        required_sdist.add(prefix + "hatch_build.py")
        required_sdist.add(prefix + "LICENSE")
        required_sdist.add(prefix + "scripts/ui.py")
        required_sdist.add(prefix + "scripts/ui.py.lock")
        missing = sorted(required_sdist - names)
        if missing:
            raise RuntimeError(f"sdist is missing runtime/build assets: {', '.join(missing)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    out_dir = args.out_dir.resolve()

    python_version = version()
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    if f'\nversion: "{python_version}"\n' not in citation:
        parser.error(f"set version and date-released in CITATION.cff for {python_version}")

    shutil.rmtree(UI / "dist", ignore_errors=True)
    if out_dir == ROOT or out_dir == UI or ROOT.is_relative_to(out_dir):
        parser.error("output directory must not contain the source checkout")
    out_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("protoneo-*.whl", "protoneo-*.tar.gz"):
        for artifact in out_dir.glob(pattern):
            artifact.unlink()
    run("uv", "run", "--locked", "scripts/ui.py", "install")
    run("uv", "run", "--locked", "scripts/ui.py", "build")
    run("uv", "build", "--python", "3.12", "--out-dir", str(out_dir))
    validate(out_dir, python_version)
    print(f"validated ProtoNeo {python_version} wheel and sdist in {out_dir}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"build_package: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
