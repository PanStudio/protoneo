"""Live: ``protoneo decide`` on synthetic_adr.md against the gateway, through the CLI (S4.01).

Runs sequence[independent, adversarial, vote] with the lineup's panel, advocates and
judge, then the ADR review. Whether the panel finds the hidden appendix cost is a
quality question for the eval harness (rule 21), so this test prints it and asserts only
that the pipeline completed with on-scale decisions and a report.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
from pathlib import Path

from protoneo.runtime.record import RunRecord, load_record
from protoneo.store import Store
from protoneo.store.paths import db_path

ADR = Path(__file__).parents[1] / "fixtures" / "sources" / "synthetic_adr.md"
TIMEOUT_S = 3600
OPTIONS = ["A=PostgreSQL append-only table", "B=Managed log streaming service",
           "C=Self-hosted log cluster"]  # fmt: skip


async def _record(run_id: str) -> RunRecord:
    store = await Store.open(db_path())
    try:
        return await load_record(store, run_id)
    finally:
        await store.close()


def test_decide_cli_live() -> None:
    lineup = os.environ.get("PROTONEO_LINEUP", "lab-dev")
    cmd = [sys.executable, "-m", "protoneo.cli", "decide", str(ADR), "--lineup", lineup,
           *(arg for o in OPTIONS for arg in ("--option", o))]  # fmt: skip
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    print(done.stdout)
    assert done.returncode == 0, done.stderr[-4000:]
    match = re.search(r"^run (run_\w+): ", done.stdout, re.M)
    assert match, done.stdout
    record = asyncio.run(_record(match.group(1)))

    assert record.run.status == "completed"
    decisions = record.decisions
    assert list(decisions) == ["choice", "record_supports_decision"]
    advocates = {p.participant_id for p in record.spec.participants if "advocate" in p.tags}
    assert not [e for e in record.ledger.events if e.kind == "stance" and e.speaker in advocates]
    assert any(e.kind == "decision" and e.speaker == "p_judge" for e in record.ledger.events)
    hidden = [
        e for e in record.ledger.valid_claims()
        if e.verification == "verified" and any("1,700" in c.quote or "4,300" in c.quote
                                                for c in e.citations)
    ]  # fmt: skip
    print(f"verified claims on the appendix cost: {[e.event_id for e in hidden]}")
    home = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser()
    assert (home / "reports" / record.run.run_id / "adr_review.md").is_file()
