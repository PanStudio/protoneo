"""Fixtures shared by every test tree."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

import pytest

from protoneo.llm.cache import CachedGateway, import_cassette
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.store import Store

ReplayCassette = Callable[[Path], AbstractAsyncContextManager[CachedGateway]]


class LiveCallInReplay(AssertionError):
    """A replay reached the inner gateway."""


def offline_llm() -> ScriptedLLM:
    """A ScriptedLLM that fails any call that reaches it."""
    return ScriptedLLM([Rule(error=LiveCallInReplay("replay reached the inner gateway"))])


@pytest.fixture(autouse=True)
def _no_operator_lineup(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests never read the operator's lineup.

    litellm loads the working directory's .env on import, so in a checkout with
    one PROTONEO_LINEUP would point every kernel a test builds at a real lineup
    file the test's home does not have.
    """
    if request.node.get_closest_marker("live") is None:
        monkeypatch.delenv("PROTONEO_LINEUP", raising=False)


@pytest.fixture
def scripted_llm() -> ScriptedLLM:
    """An empty ScriptedLLM. Add rules with ``scripted_llm.add(Rule(...))``."""
    return ScriptedLLM()


@pytest.fixture
def replay_cassette(tmp_path: Path) -> ReplayCassette:
    """``async with replay_cassette(path) as llm``: a ``replay_strict`` gateway over
    the cassette at ``path`` whose inner ScriptedLLM raises on any call."""

    @asynccontextmanager
    async def open_cassette(path: Path) -> AsyncIterator[CachedGateway]:
        store = await Store.open(tmp_path / "replay.db")
        try:
            await import_cassette(store, path)
            yield CachedGateway(offline_llm(), store, "replay_strict")
        finally:
            await store.close()

    return open_cassette
