"""Fixtures shared by every test tree."""

from __future__ import annotations

import pytest

from protoneo.llm.testing import ScriptedLLM


@pytest.fixture
def scripted_llm() -> ScriptedLLM:
    """An empty ScriptedLLM. Add rules with ``scripted_llm.add(Rule(...))``."""
    return ScriptedLLM()
