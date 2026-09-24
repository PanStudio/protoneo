"""Tool contracts, the registry and the built-in local tools (architecture §8.3, I-11)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from protoneo.core.spec import Confidentiality, ParticipantSpec
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.ledger.views import LedgerView, Visibility
from protoneo.sources.parsers import parse
from protoneo.sources.service import SourceService
from protoneo.store import Store
from protoneo.tools.base import BuiltinTool, ToolContext, ToolResult, ToolSpec
from protoneo.tools.registry import ToolRegistry, default_tool_registry

T0 = datetime(2026, 1, 1, tzinfo=UTC)
PANEL = [
    ParticipantSpec(participant_id=pid, kind="ai", role=pid, model="m", capabilities={"assess"})
    for pid in ("p_a", "p_b", "p_c")
]
DOC = "# Intro\n\nAlpha systems store checkpoints.\n\n## Method\n\nWe measure throughput.\n"


@pytest.fixture
async def store(tmp_path: Path) -> AsyncIterator[Store]:
    s = await Store.open(tmp_path / "data" / "protoneo.db")
    try:
        yield s
    finally:
        await s.close()


def _events() -> list[LedgerEvent]:
    speakers = ["p_a", "p_b", "p_c", "p_a", "p_b"]
    return [
        LedgerEvent(
            run_id="r1",
            seq=i,
            event_id=f"e{i}",
            local_id=f"l{i}",
            kind="note",
            speaker=who,
            text=f"note {i}",
            verification="not_applicable",
            created_at=T0,
        )  # fmt: skip
        for i, who in enumerate(speakers, start=1)
    ]


def _ctx(
    store: Store,
    *,
    confidentiality: Confidentiality = "standard",
    source_ids: list[str] | None = None,
    visibility: Visibility | None = None,
) -> ToolContext:
    view = None
    if visibility is not None:
        view = LedgerView.build(
            reduce(_events()), viewer_id="p_a", visibility=visibility, participants=PANEL,
            run_id="r1", seed=3,
        )  # fmt: skip
    return ToolContext(
        run_id="r1", viewer_id="p_a", source_ids=source_ids or [],
        confidentiality=confidentiality, view=view, store=store,
    )  # fmt: skip


class NetTool(BuiltinTool):
    spec = ToolSpec(
        name="dummy.net",
        description="Leaves the machine.",
        parameters={"type": "object", "properties": {}},
        network=True,
    )

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return ToolResult(content="ok")


def test_builtin_schemas_are_valid_json_schema_and_wire_names_resolve() -> None:
    registry = default_tool_registry()
    assert registry.names == ["ledger.query", "source.read", "source.search"]
    for name in registry.names:
        tool = registry.get(name)
        Draft202012Validator.check_schema(tool.spec.parameters)
        wire = tool.spec.to_def()
        assert wire.name == name.replace(".", "_") and "." not in wire.name
        assert registry.get(wire.name) is tool
        assert tool.spec.network is False


async def test_blind_ledger_query_returns_only_own_events(store: Store) -> None:
    tool = default_tool_registry().get("ledger.query")
    blind = await tool.call({}, _ctx(store, visibility="blind"))
    assert not blind.error and blind.events == ["e1", "e4"]
    assert "p_b" not in blind.content and "note 2" not in blind.content
    other = await tool.call({"speaker": "Panelist A"}, _ctx(store, visibility="blind"))
    assert other.events == []

    anonymized = await tool.call({"limit": 2}, _ctx(store, visibility="anonymized"))
    assert anonymized.events == ["e4", "e5"] and "showing the latest 2" in anonymized.content
    assert "p_b" not in anonymized.content and "Panelist" in anonymized.content


async def test_confidential_context_excludes_network_tools(store: Store) -> None:
    registry = default_tool_registry()
    registry.register(NetTool)
    allow = ["dummy.net", "ledger_query", "source.search"]
    standard = registry.available(_ctx(store, visibility="open", source_ids=["x"]), allow)
    assert [t.spec.name for t in standard] == ["dummy.net", "ledger.query", "source.search"]
    ctx = _ctx(store, confidentiality="confidential", visibility="open", source_ids=["x"])
    assert [t.spec.name for t in registry.available(ctx, allow)] == [
        "ledger.query",
        "source.search",
    ]
    assert (await NetTool().call({}, ctx)).error
    assert registry.available(_ctx(store), allow) == [registry.get("dummy.net")]


async def test_source_tools_return_marked_citable_spans(store: Store) -> None:
    row = await SourceService(store, parse_fn=parse).ingest_text(DOC, title="doc")
    registry = default_tool_registry()
    ctx = _ctx(store, source_ids=[row.source_id])

    hits = await registry.get("source_search").call({"query": "throughput", "k": 3}, ctx)
    assert not hits.error and hits.spans
    span = await store.spans.get(row.source_id, hits.spans[0])
    assert span is not None and f"⟦s:{span.seq}⟧ We measure throughput." in hits.content

    read = await registry.get("source.read").call({"spans": [f"s:{span.seq}", "s:999"]}, ctx)
    assert read.spans == [span.span_id] and "Not found: s:999" in read.content
    ranged = await registry.get("source.read").call({"from_seq": 0, "to_seq": 1}, ctx)
    assert ranged.content.startswith("⟦s:0⟧ # Intro") and len(ranged.spans) == 2

    bad = await registry.get("source.search").call({"query": "x", "k": 50}, ctx)
    assert bad.error and "'k'" in bad.content


def test_registry_rejects_duplicate_names() -> None:
    registry = ToolRegistry()
    registry.register(NetTool)
    with pytest.raises(Exception, match="already registered"):
        registry.register(NetTool)
