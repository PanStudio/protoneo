#!/usr/bin/env bash
# Regenerate the UI API contract. When the server exposes `protoneo openapi`,
# its output replaces ui/openapi.json; otherwise the committed file is kept.
# Then ui/src/kernel/api/schema.d.ts is regenerated from ui/openapi.json.
set -euo pipefail

cd "$(dirname "$0")/.."

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT

# The command is probed by running it: the pre-S1.15 CLI rejects the unknown
# argument with a nonzero exit, and its --help exits 0, so --help cannot tell.
if uv run protoneo openapi >"$tmp" 2>/dev/null \
  && node -e 'const s = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")); if (!s.openapi || !s.paths) process.exit(1)' "$tmp"; then
  cp "$tmp" ui/openapi.json
  echo "ui/openapi.json regenerated from protoneo openapi"
else
  echo "protoneo openapi is not available; keeping the committed ui/openapi.json"
fi

npm --prefix ui exec -- openapi-typescript ui/openapi.json -o ui/src/kernel/api/schema.d.ts
