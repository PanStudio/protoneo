"""Your choice on a decision run: stored once the panel has finished, one per run."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from apps.decision.manifest import manifest
from protoneo.api.factory import create_app
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context
from protoneo.store.gateways.rows import RunRow

PREFIX = "/api/v1/apps/decision"
OPTIONS = [{"option_id": "A", "label": "Keep PostgreSQL"}, {"option_id": "B", "label": "BrokerA"}]


def _run(run_id: str, *, app: str = "decision", status: str = "completed") -> RunRow:
    return RunRow(
        run_id=run_id, app=app, spec={"meta": {"options": OPTIONS}}, spec_hash="h",
        status=status, created_at="2026-11-13T09:00:00Z",
    )  # fmt: skip


@pytest.mark.asyncio
async def test_a_choice_is_stored_listed_and_taken_back(tmp_path: Path) -> None:
    ctx = await build_context(
        tmp_path, ScriptedLLM(), manifests=[manifest], db_path=tmp_path / "test.db"
    )
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    try:
        async with app.router.lifespan_context(app):
            async with ctx.store.tx() as tx:
                for row in (_run("run_done"), _run("run_live", status="running"),
                            _run("run_other", app="review")):  # fmt: skip
                    await ctx.store.runs.insert(tx, row)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:
                assert (await client.get(f"{PREFIX}/choices")).json() == []

                chosen = await client.put(f"{PREFIX}/runs/run_done/choice", json={"option_id": "B"})
                assert chosen.status_code == 200, chosen.text
                assert chosen.json()["option_id"] == "B" and chosen.json()["chosen_at"]
                again = await client.put(f"{PREFIX}/runs/run_done/choice", json={"option_id": "A"})
                listed = (await client.get(f"{PREFIX}/choices")).json()
                assert listed == [again.json()] and listed[0]["option_id"] == "A"

                choice = f"{PREFIX}/runs/run_done/choice"
                assert (await client.put(choice, json={"option_id": "Z"})).status_code == 422
                early = await client.put(f"{PREFIX}/runs/run_live/choice", json={"option_id": "A"})
                assert early.status_code == 409
                for run_id in ("run_other", "run_none"):
                    missing = await client.put(
                        f"{PREFIX}/runs/{run_id}/choice", json={"option_id": "A"}
                    )
                    assert missing.status_code == 404

                overview = (await client.get(f"{PREFIX}/overview")).json()
                runs = await client.get("/api/v1/runs", params={"app": "decision", "limit": 50})
                assert overview == {"runs": runs.json()["items"], "choices": listed}
                assert {r["run_id"] for r in overview["runs"]} == {"run_done", "run_live"}

                back = await client.put(f"{PREFIX}/runs/run_done/choice", json={"option_id": None})
                assert back.json() == {"run_id": "run_done", "option_id": None, "chosen_at": None}
                assert (await client.get(f"{PREFIX}/choices")).json() == []
    finally:
        await ctx.close()
