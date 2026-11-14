"""Live: a seat whose first turn is cut off at the token limit gets a fresh turn (job_ab68ebdf).

The generic panel runs on the lineup's dev role. Every attempt of p_methods'
first turn is sent with a 64-token output budget, so the real model stops on
``length``; the retry step sends the seat's normal budget. The run must
complete with that seat failed in step 0 and accepted in step 1, and the
retry prompts must name the token limit. The run writes to a temporary
database (``PROTONEO_DB``).
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

import pytest

from protoneo.api.v1.runner import run_spec
from protoneo.cli import run_parser
from protoneo.llm.gateway import TokenCallback
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.llm.types import LLMRequest, LLMResult, ModelInfo
from protoneo.store import Store

SPEC = Path(__file__).parents[2] / "examples" / "specs" / "generic_debate.yaml"
SEAT = "p_methods"


class StarveFirstTurn:
    """Passes calls through, but gives the seat's first turn a 64-token budget."""

    def __init__(self, inner: LiteLLMGateway) -> None:
        self.inner = inner
        self.first_turn: str | None = None
        self.retry_prompts: list[str] = []

    def capabilities(self, model: str) -> ModelInfo:
        return self.inner.capabilities(model)

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        if req.tags.get("participant_id") == SEAT:
            self.first_turn = self.first_turn or req.tags["turn_id"]
            if req.tags["turn_id"] == self.first_turn:
                self.retry_prompts.append(req.messages[-1].content)
                inference = req.inference.model_copy(update={"max_tokens": 64})
                req = req.model_copy(update={"inference": inference})
        return await self.inner.generate(req, on_token=on_token)


async def test_cut_off_seat_is_retried_and_the_run_completes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lineup = os.environ.get("PROTONEO_LINEUP")
    if not lineup:
        pytest.skip("needs PROTONEO_LINEUP")
    db = tmp_path / "protoneo.db"
    monkeypatch.setenv("PROTONEO_DB", str(db))
    loaded = Lineup.load(lineup)
    base, key = loaded.endpoint()
    llm = StarveFirstTurn(
        LiteLLMGateway.for_openai_compatible(base, key, model_info=loaded.model_infos())
    )
    out = io.StringIO()
    args = run_parser().parse_args([str(SPEC), "--lineup", lineup])
    code = await run_spec(args, llm=llm, out=out)
    print("\n".join(line for line in out.getvalue().splitlines() if line.startswith("run ")))
    assert code == 0, out.getvalue()[-4000:]

    store = await Store.open(db)
    try:
        [run] = await store.runs.list()
        turns = await store.turns.list_for_run(run.run_id)
    finally:
        await store.close()
    seat = [(t.step_index, t.status, t.attempts, t.model_served) for t in turns
            if t.participant_id == SEAT]  # fmt: skip
    print(json.dumps({"run": run.status, "seat": seat, "usage": run.usage}))
    assert run.status == "completed"
    assert [(s[0], s[1]) for s in seat] == [(0, "failed"), (1, "accepted")]
    assert any("was cut off before the JSON object closed" in p for p in llm.retry_prompts[1:])
