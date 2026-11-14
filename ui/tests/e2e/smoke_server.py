"""Server for the UI smoke test: the real app with a scripted review panel.

Replay cassettes (S1.08) are not built yet, so the panel is the scripted
responder the review end-to-end tests use. No network is touched: the lineup
is synthetic and every model call is answered by the script. The home
directory is fresh on every start and the token is fixed for the test.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

from apps.review.manifest import ReviewApp  # noqa: E402
from protoneo.api.factory import create_app  # noqa: E402
from protoneo.llm.testing import ScriptedLLM  # noqa: E402
from protoneo.runtime.context import build_context  # noqa: E402
from protoneo.sources.parsers import parse  # noqa: E402
from tests.apps.review.conftest import LINEUP_YAML, review_respond  # noqa: E402

TOKEN = "smoke-token"
PORT = int(os.environ.get("SMOKE_PORT", "5099"))


async def main() -> None:
    import uvicorn

    home = Path(tempfile.mkdtemp(prefix="protoneo-smoke-", dir=os.environ.get("SMOKE_TMP")))
    (home / "lineups").mkdir()
    (home / "lineups" / "synthetic.yaml").write_text(LINEUP_YAML, encoding="utf-8")
    os.environ["PROTONEO_HOME"] = str(home)
    review = ReviewApp()
    ctx = await build_context(
        home, ScriptedLLM(default=review_respond), manifests=[review.manifest()],
        lineup="synthetic", parse_fn=parse,
    )  # fmt: skip
    try:
        app = create_app(ctx, [], token=TOKEN, cors_origins=[])
        config = uvicorn.Config(
            app, host="127.0.0.1", port=PORT, lifespan="on", log_level="warning"
        )
        await uvicorn.Server(config).serve()
    finally:
        await ctx.close()


if __name__ == "__main__":
    asyncio.run(main())
