"""Live: interview one panelist of a completed review run about a crux (S2.05).

Works on a copy of the real store (SQLite backup API) under a temp
``PROTONEO_HOME``, so the real record never changes. Picks the latest
completed ``review`` run, the first criterion crux, and the extreme stance
holder farthest from the decision, then asks it why through the lineup's
gateway. The answer must commit as a cited ``answer`` and no decision may move.
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
import time
from pathlib import Path

import pytest

from apps.review.policy import ReviewPolicy
from protoneo.core.spec import Span
from protoneo.ledger.state import LedgerState
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.probes.interview import InterviewProbe
from protoneo.runtime.record import RunRecord, load_record
from protoneo.sources.service import SourceService
from protoneo.store import Store
from protoneo.tools.registry import default_tool_registry

REAL_DB = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser() / "data/protoneo.db"


def _copy_store(dest: Path) -> Path:
    if not REAL_DB.is_file():
        pytest.skip(f"no store at {REAL_DB}")
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / "protoneo.db"
    src = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def _latest_review_run(db: Path) -> str:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT run_id FROM runs WHERE app = 'review' AND status = 'completed' "
            "ORDER BY finished_at DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        pytest.skip("no completed review run in the store")
    return str(row[0])


def _pick(record: RunRecord) -> tuple[str, str, float, str]:
    """(criterion_id, participant_id, value, stance event id) of the extreme to ask."""
    state: LedgerState = record.ledger
    decisions = record.decisions
    for crux in state.cruxes(record.spec.criteria):
        if crux.kind != "criterion" or crux.criterion_id not in decisions:
            continue
        cid = crux.criterion_id
        decided = float(decisions[cid].value)  # type: ignore[arg-type]
        pid = max(crux.extremes, key=lambda p: abs(float(crux.values[p]) - decided))  # type: ignore[arg-type]
        stance = state.current_stance(pid, cid)
        assert stance is not None and stance.value is not None
        return cid, pid, float(stance.value), stance.event_id  # type: ignore[arg-type]
    pytest.skip("the run has no criterion crux")


async def _interview(tmp: Path) -> None:
    db = _copy_store(tmp / "data")
    run_id = _latest_review_run(db)
    store = await Store.open(db, artifact_root=tmp / "data" / "artifacts")
    try:
        before = await load_record(store, run_id)
        cid, pid, value, stance_id = _pick(before)
        crit = before.spec.criterion(cid)
        decided = before.decisions[cid].value
        lineup = Lineup.load(os.environ.get("PROTONEO_LINEUP", "lab-dev"))
        base, key = lineup.endpoint()
        gateway = LiteLLMGateway.for_openai_compatible(base, key, model_info=lineup.model_infos())
        await gateway.discover()
        sources = SourceService(store)

        async def spans_for(ids: list[str]) -> list[Span]:
            return [s for i in ids for s in await sources.spans(i)]

        probe = InterviewProbe(
            store, gateway, default_tool_registry(), {before.spec.policy: ReviewPolicy()},
            spans_for,
        )  # fmt: skip
        question = (
            f"Why did you rate {crit.title} ({cid}) at {value:g} while the panel decided "
            f"{decided} and others disagree? Cite the source."
        )
        started = time.monotonic()
        ans = await probe.interview(run_id, pid, question, about=stance_id)
        elapsed = time.monotonic() - started
        after = await load_record(store, run_id)
        await sources.close()
    finally:
        await store.close()

    model = before.spec.participant(pid).model
    print(f"\nrun {run_id} | participant {pid} | criterion {cid} = {value:g} (decided {decided})")
    print(f"model requested {ans.model_requested} served {ans.model_served} ({model})")
    print(f"status {ans.status} | attempts {ans.attempts} | {elapsed:.1f}s")
    print(f"verification {ans.verification} | citations {[c.status for c in ans.citations]}")
    print(f"violations {ans.violations} | error {ans.error}")
    print(f"answer: {ans.text[:300]}")

    assert ans.status == "accepted", ans.violations or ans.error
    assert ans.answer_event_ids and all(e.kind in ("answer", "note") for e in ans.events)
    assert ans.citations
    committed = after.ledger.event(ans.answer_event_ids[0])
    assert committed.kind == "answer" and committed.targets == [ans.question_event_id]
    assert after.decisions == before.decisions


def test_interview_live(tmp_path: Path) -> None:
    asyncio.run(_interview(tmp_path))
