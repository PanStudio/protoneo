"""Opt-in PanCode smoke test on a disposable text manuscript.

PROTONEO_LIVE_CONNECTION picks the PanCode connection and PROTONEO_LIVE_WRITER a
workspace-editing agent (such as panwrite-section-writer); both are optional.
"""

from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path

import pytest

from apps.write.agent import AgentRunner

pytestmark = [
    pytest.mark.live,
    pytest.mark.enable_socket,
    pytest.mark.skipif(
        os.environ.get("PROTONEO_LIVE") != "1" or shutil.which("pancode") is None,
        reason="requires PROTONEO_LIVE=1 and pancode on PATH",
    ),
]


@pytest.mark.asyncio
async def test_agent_edits_disposable_manuscript(tmp_path: Path) -> None:
    paper = tmp_path / "paper.md"
    paper.write_text("# Methods\n\nThe sample has ten observations.\n")
    result = await asyncio.wait_for(
        AgentRunner().run_turn(
            tmp_path,
            "Add the exact sentence 'The sample size is ten.' after the existing "
            "methods sentence in paper.md. Change nothing else.",
            turn_id="wt_live",
            target_id=os.environ.get("PROTONEO_LIVE_CONNECTION") or None,
            writer=os.environ.get("PROTONEO_LIVE_WRITER") or None, timeout=240,
        ),
        timeout=260,
    )
    assert result.exit_code == 0, result.error
    assert "The sample size is ten." in paper.read_text()
