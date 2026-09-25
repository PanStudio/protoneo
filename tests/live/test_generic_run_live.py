"""Live: ``protoneo run examples/specs/generic_debate.yaml`` completes on the lineup's dev role.

The run writes to a temporary database (``PROTONEO_DB``), so the real store
never changes. It needs a lineup (``PROTONEO_LINEUP``) with a ``dev`` role.
"""

from __future__ import annotations

import io
import os
from pathlib import Path

import pytest

from protoneo.api.v1.runner import run_spec
from protoneo.cli import run_parser
from protoneo.store import Store

SPEC = Path(__file__).parents[2] / "examples" / "specs" / "generic_debate.yaml"


async def test_generic_debate_completes_on_the_dev_role(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lineup = os.environ.get("PROTONEO_LINEUP")
    if not lineup:
        pytest.skip("needs PROTONEO_LINEUP")
    db = tmp_path / "protoneo.db"
    monkeypatch.setenv("PROTONEO_DB", str(db))
    out = io.StringIO()
    code = await run_spec(run_parser().parse_args([str(SPEC), "--lineup", lineup]), out=out)
    summary = [line for line in out.getvalue().splitlines() if line.startswith(("run ", "  "))]
    print("\n".join(summary))
    assert code == 0, out.getvalue()[-4000:]

    store = await Store.open(db)
    try:
        [run] = await store.runs.list()
        turns = await store.turns.list_for_run(run.run_id)
        ledger = await store.ledger.read(run.run_id)
    finally:
        await store.close()
    assert run.status == "completed"
    assert {t.status for t in turns} == {"accepted"} and len(turns) == 4
    decisions = [e for e in ledger if e.kind == "decision" and e.criterion_id == "soundness"]
    assert decisions and decisions[-1].value in (1, 2, 3, 4)
