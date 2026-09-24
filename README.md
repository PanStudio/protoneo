# ProtoNeo

Structured deliberation engine. Panels of AI and human participants assess sources, argue over evidence, and reach auditable decisions. ProtoNeo Review (`apps/`) is the first application.

```bash
uv sync
npm --prefix ui ci && npm --prefix ui run build
uv run protoneo --host 127.0.0.1 --port 5002
uv run pytest -q
```

License: AGPL-3.0
