"""Source modes (§8.4, rule 10): full when it fits, else retrieval or pack, else a named error."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest

from protoneo.core.errors import ContextBudgetExceeded
from protoneo.core.spec import Span
from protoneo.core.turns import TurnRequest
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.llm.types import ModelCapability, ModelInfo, ToolCall
from protoneo.participants import TurnContext, TurnExecutor
from protoneo.participants.source_mode import choose_source_mode
from protoneo.sources.parsers import parse
from protoneo.sources.segment import row_to_span
from protoneo.sources.service import SourceService
from protoneo.store import Store

FILLER = "The cluster ran the workload again under the same settings as before. " * 6


@pytest.fixture
async def store(tmp_path: Path) -> AsyncIterator[Store]:
    s = await Store.open(tmp_path / "data" / "protoneo.db")
    try:
        yield s
    finally:
        await s.close()


def _spans() -> list[Span]:
    texts = ["# Intro", *(FILLER for _ in range(20)), "# Evaluation",
             "Checkpoint latency fell by forty percent on the burst buffer tier.",
             *(FILLER for _ in range(20))]  # fmt: skip
    return [
        Span(source_id="src1", span_id=f"src1:{i:05d}", seq=i,
             kind="heading" if t.startswith("#") else "paragraph", text=t)
        for i, t in enumerate(texts)
    ]  # fmt: skip


def _plan(window: int, *, tools: bool, query: str = "checkpoint latency burst buffer") -> object:
    return choose_source_mode(
        _spans(), query=query, context_window=window, overhead_tokens=200, max_tokens=500,
        tool_calling=tools,
    )  # fmt: skip


def test_each_mode_by_window() -> None:
    assert _plan(100_000, tools=True).mode == "full"
    retrieval = _plan(2_000, tools=True)
    assert retrieval.mode == "retrieval"
    assert retrieval.tools == ("source.search", "source.read")
    assert "⟦s:21⟧ Evaluation" in retrieval.text
    assert "Checkpoint latency" not in retrieval.text
    pack = _plan(2_000, tools=False)
    assert pack.mode == "pack" and pack.tools == ()
    assert "⟦s:22⟧ Checkpoint latency fell" in pack.text


def test_nothing_fits_names_the_numbers() -> None:
    with pytest.raises(ContextBudgetExceeded, match=r"outline alone about \d+, over the -?\d+"):
        _plan(600, tools=True)


async def test_retrieval_turn_reads_and_cites_a_span_not_in_its_prompt(
    make_ctx: Callable[..., TurnContext], turn_request: TurnRequest, store: Store
) -> None:
    doc = (
        "# Intro\n\n"
        + "\n\n".join(FILLER for _ in range(40))
        + ("\n\n# Evaluation\n\nCheckpoint latency fell by forty percent.\n")
    )
    row = await SourceService(store, parse_fn=parse).ingest_text(doc, title="doc")
    spans = [row_to_span(r) for r in await store.spans.list(row.source_id)]
    target = next(s for s in spans if "Checkpoint latency" in s.text)
    ctx = make_ctx(store=store, spans=spans)
    model = ctx.participant.model or ""
    small = ModelInfo(
        model_id=model, provider="scripted", max_context=6_500, locality="local",
        capabilities={ModelCapability.FUNCTION_CALLING, ModelCapability.STRUCTURED_OUTPUT},
    )  # fmt: skip
    read = ToolCall(id="call_1", name="source_read", arguments={"spans": [f"s:{target.seq}"]})
    cite = {
        "span_id": f"s:{target.seq}",
        "event_id": None,
        "quote": "Checkpoint latency fell by forty percent",
    }
    final = {"events": [{
        "local_id": "c1", "kind": "claim", "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "Latency fell.", "value": None, "confidence": None,
        "citations": [cite], "tags": [], "ext": {"outcome": None},
    }]}  # fmt: skip
    llm = ScriptedLLM(
        [Rule(when=lambda r: bool(r.tools), tool_calls=[read], times=1),
         Rule(when=lambda r: bool(r.tools), content="Read it."),
         Rule(when=lambda r: not r.tools, content=final)],
        models={model: small},
    )  # fmt: skip
    out = await TurnExecutor(llm).execute(turn_request, ctx)

    first = llm.calls[0]
    assert "Checkpoint latency" not in first.messages[1].content
    assert [t.name for t in first.tools] == ["source_search", "source_read"]
    assert out.status == "accepted", out.violations
    assert out.events[0].verification == "verified"
    assert out.events[0].citations[0].span_id == target.span_id


def test_pack_shows_tables_first_and_names_the_sections_left_out() -> None:
    table = "| node | runtime |\n| --- | --- |\n| a | 12 |"
    spans = [
        *_spans(),
        Span(source_id="src1", span_id="src1:00042", seq=42, kind="heading", text="# Results"),
        Span(source_id="src1", span_id="src1:00043", seq=43, kind="table", text=table),
    ]
    plan = choose_source_mode(
        spans, query="checkpoint latency burst buffer", context_window=2_000,
        overhead_tokens=200, max_tokens=500, tool_calling=False,
    )  # fmt: skip
    assert plan.mode == "pack"
    assert "⟦s:43⟧ | node | runtime |" in plan.text
    assert "⟦s:22⟧ Checkpoint latency fell" in plan.text
    assert "Sections with no span shown: Intro." in plan.text
    assert plan.coverage()["sections_omitted"] == ["Intro"]
    assert plan.spans_shown < plan.spans_total == 42


def test_machine_described_spans_are_explained_only_when_present() -> None:
    plain = choose_source_mode(
        _spans(), query="", context_window=0, overhead_tokens=0, max_tokens=0, tool_calling=False
    )
    assert "weaker evidence" not in plain.text
    figure = Span(source_id="src1", span_id="src1:00099", seq=99, kind="figure",
                  text="[Figure description] A bar chart; the second bar is near 40.")  # fmt: skip
    plan = choose_source_mode(
        [*_spans(), figure], query="", context_window=0, overhead_tokens=0, max_tokens=0,
        tool_calling=False,
    )  # fmt: skip
    note = plan.text.split("\n\n", 1)[0]
    assert "[Figure description] holds a vision model's description of a figure" in note
    assert "weaker evidence" in note and "[Equation]" not in note
