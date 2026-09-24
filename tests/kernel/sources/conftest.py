"""Shared fixtures for source ingest tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from protoneo.sources.parsers import ParseOutput, ParseRequest, parse
from protoneo.store import Store


class CountingParser:
    """The real in-process parser, counting calls. Injected so no process pool starts."""

    def __init__(self) -> None:
        self.calls: list[ParseRequest] = []

    def __call__(self, request: ParseRequest) -> ParseOutput:
        self.calls.append(request)
        return parse(request)


@pytest.fixture
async def store(tmp_path: Path) -> AsyncIterator[Store]:
    s = await Store.open(tmp_path / "data" / "protoneo.db")
    try:
        yield s
    finally:
        await s.close()


@pytest.fixture
def counting_parser() -> CountingParser:
    return CountingParser()
