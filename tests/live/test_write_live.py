"""Opt-in the coding agent smoke test on a disposable text manuscript."""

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
        os.environ.get("PROTONEO_LIVE") != "1" or shutil.which("coding-agent") is None,
        reason="requires PROTONEO_LIVE=1 and coding-agent on PATH",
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
            timeout=120,
        ),
        timeout=130,
    )
    assert result.exit_code == 0, result.error
    assert "The sample size is ten." in paper.read_text()
