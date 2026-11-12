#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Generate OpenAPI and TypeScript together; --check rejects stale committed contracts."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    environment = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    environment["PYTHONHASHSEED"] = "0"
    result = subprocess.run(
        ["uv", "run", "--locked", "protoneo", "openapi"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )
    document = json.loads(result.stdout)
    if not document.get("openapi") or not isinstance(document.get("paths"), dict):
        raise RuntimeError("the backend returned an invalid OpenAPI document")
    with tempfile.TemporaryDirectory(prefix="protoneo-api-") as temporary:
        schema = Path(temporary) / "openapi.json"
        types = Path(temporary) / "schema.d.ts"
        schema.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
        subprocess.run(
            ["uv", "run", "--locked", "scripts/ui.py", "api-types", str(schema), "-o", str(types)],
            cwd=ROOT,
            check=True,
            env=environment,
        )
        outputs = {ROOT / "ui/openapi.json": schema, ROOT / "ui/src/kernel/api/schema.d.ts": types}
        for target, generated in outputs.items():
            if args.check:
                if not target.exists() or target.read_bytes() != generated.read_bytes():
                    raise SystemExit(
                        f"{target.relative_to(ROOT)} is stale; "
                        "run uv run --locked scripts/gen_api.py"
                    )
            else:
                target.write_bytes(generated.read_bytes())
    print("API contracts are current" if args.check else "API contracts regenerated")


if __name__ == "__main__":
    main()
