"""Paper analysis invariants (D-27, D-33) with ScriptedLLM: anchors, counts, retries, resume."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from apps.review.analysis import AnalysisWorker, analysis_worker
from apps.review.analysis.models import AnalysisNode, PaperAnalysis
from apps.review.analysis.store import AnalysisStore
from apps.review.batch import create_batch, run_batch
from apps.review.manifest import ReviewApp
from apps.review.orchestrate import review_file
from protoneo.llm.testing import Rule, ScriptedLLM, default_model_info
from protoneo.llm.types import LLMRequest, ToolCall
from protoneo.runtime.context import KernelContext, build_context
from protoneo.sources.parsers import IngestOptions, parse
from protoneo.tools.base import ToolContext, ToolResult
from tests.apps.review.conftest import LINEUP_YAML, analysis_claims, review_respond

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
EMPTY_GRAPH = Rule(tags={"kind": "analysis_graph"}, content={"nodes": [], "edges": []})
INVENTED = "this sentence appears nowhere in the fixture document at all"


async def _kernel(home: Path, llm: ScriptedLLM, lineup: str = "synthetic") -> KernelContext:
    return await build_context(
        home, llm, manifests=[ReviewApp().manifest()], lineup=lineup, parse_fn=parse
    )


async def _source(ctx: KernelContext) -> str:
    row = await ctx.sources.ingest_file(FIXTURE, IngestOptions())
    assert row.status == "ready"
    return row.source_id


async def _query(ctx: KernelContext, source_id: str, **args: Any) -> ToolResult:
    tool_ctx = ToolContext(
        run_id="r", viewer_id="p", source_ids=[source_id], confidentiality="standard",
        store=ctx.store,
    )  # fmt: skip
    return await ctx.tools.get("review.graph.query").call(args, tool_ctx)


def _claims(transform: Callable[[dict[str, Any]], None]) -> Rule:
    def respond(req: LLMRequest) -> dict[str, Any]:
        out = analysis_claims(req)
        transform(out)
        return out

    return Rule(tags={"kind": "analysis_claims"}, content=respond)


def _by_label(analysis: PaperAnalysis) -> dict[str, AnalysisNode]:
    return {n.label: n for n in analysis.nodes}


@pytest.mark.asyncio
async def test_unverifiable_quote_is_flagged_and_the_tool_hides_it(lineup_home: Path) -> None:
    def falsify(out: dict[str, Any]) -> None:
        out["nodes"][1]["evidence"] = [{**out["nodes"][1]["evidence"][0], "quote": INVENTED}]

    ctx = await _kernel(lineup_home, ScriptedLLM([_claims(falsify), EMPTY_GRAPH]))
    try:
        source_id = await _source(ctx)
        analysis = await analysis_worker(ctx).wait(source_id)
        answer = await _query(ctx, source_id, query="overview")
    finally:
        await ctx.close()

    assert analysis.status == "done" and analysis.dropped == 0
    nodes = _by_label(analysis)
    claim = nodes["The headline claim"]
    assert not claim.verified and claim.citations[0].verification == "unverified"
    assert nodes["The main contribution"].verified
    shown = {r["label"]: r for r in answer.data["results"]}
    assert list(shown) == ["The main contribution"]
    assert answer.data["hidden_unverified"] == 1
    assert shown["The main contribution"]["evidence"][0]["span"].startswith("⟦s:")
    assert answer.spans == [nodes["The main contribution"].citations[0].span_id]


@pytest.mark.asyncio
async def test_unknown_spans_and_endpoints_are_dropped_and_counted(lineup_home: Path) -> None:
    def spoil(out: dict[str, Any]) -> None:
        good = out["nodes"][0]["evidence"][0]
        out["nodes"][1]["evidence"] = [{"span": "s:99999", "quote": "anything"}]  # node gone
        out["nodes"][2]["evidence"] = []  # node gone
        out["nodes"][3]["evidence"] = [good, {"span": "s:99999", "quote": "x"}]  # one quote gone
        out["nodes"].append({"id": "bad", "type": "method", "label": "wrong stage",
                             "detail": "", "evidence": [good]})  # fmt: skip
        out["nodes"].append({**out["nodes"][0], "id": "again", "label": " THE  main contribution"})

    ctx = await _kernel(lineup_home, ScriptedLLM([_claims(spoil), EMPTY_GRAPH]))
    try:
        analysis = await analysis_worker(ctx).wait(await _source(ctx))
    finally:
        await ctx.close()

    # Dropped: two nodes without an anchor, one quote, the wrong-stage node, and all three
    # edges, since each has an endpoint among the dropped nodes.
    assert analysis.dropped == 7
    assert [n.label for n in analysis.nodes] == ["The main contribution", "A stated assumption"]
    assert analysis.edges == []
    assert len(analysis.nodes[1].citations) == 1


@pytest.mark.asyncio
async def test_contract_failure_retries_once_and_keeps_the_first_stage(lineup_home: Path) -> None:
    rejected = "free text instead of the object"
    bad = Rule(tags={"kind": "analysis_graph"}, content=rejected, times=2)
    llm = ScriptedLLM([bad], default=review_respond)
    ctx = await _kernel(lineup_home, llm)
    try:
        source_id = await _source(ctx)
        worker = analysis_worker(ctx)
        failed = await worker.wait(source_id)
        retry = llm.calls_matching(kind="analysis_graph")[1].messages[-1].content
        again = await worker.wait(source_id)
    finally:
        await ctx.close()

    assert failed.status == "failed" and failed.version == 1
    assert failed.error is not None and failed.error.startswith("graph: ContractViolation")
    assert [s.status for s in failed.stages] == ["done", "failed"]
    assert [n.type for n in failed.nodes] == ["contribution", "claim", "limitation", "assumption"]
    assert failed.usage["total_tokens"] > 0
    assert "PREVIOUS ATTEMPT WAS REJECTED" in retry and rejected not in retry
    # A rebuild runs only the stage that failed.
    assert again.status == "done" and again.version == 2 and again.error is None
    assert llm.count(kind="analysis_claims") == 1 and llm.count(kind="analysis_graph") == 3


@pytest.mark.asyncio
async def test_ensure_twice_builds_once(lineup_home: Path) -> None:
    llm = ScriptedLLM(default=review_respond)
    ctx = await _kernel(lineup_home, llm)
    try:
        source_id = await _source(ctx)
        worker = analysis_worker(ctx)
        await worker.ensure(source_id)
        await worker.ensure(source_id)
        done = await worker.wait(source_id)
        await worker.ensure(source_id)
        await worker.idle()
    finally:
        await ctx.close()

    assert done.status == "done" and done.nodes and all(n.verified for n in done.nodes)
    assert {e.type for e in done.edges} >= {"supports", "evaluated_on", "produces"}
    assert llm.count(kind="analysis_claims") == 1 and llm.count(kind="analysis_graph") == 1
    request = llm.calls_matching(kind="analysis_claims")[0]
    assert request.seed == 0 and request.inference.temperature == 0
    assert request.response_format is not None


@pytest.mark.asyncio
async def test_too_large_source_fails_without_a_call(lineup_home: Path) -> None:
    tiny = LINEUP_YAML.replace("context_window: 131072", "context_window: 200")
    (lineup_home / "lineups" / "tiny.yaml").write_text(tiny, encoding="utf-8")
    llm = ScriptedLLM(default=review_respond)
    ctx = await _kernel(lineup_home, llm, lineup="tiny")
    try:
        analysis = await analysis_worker(ctx).wait(await _source(ctx))
    finally:
        await ctx.close()

    assert analysis.status == "failed" and llm.calls == []
    assert analysis.error is not None and analysis.error.startswith("claims: ContextBudgetExceeded")
    assert [s.status for s in analysis.stages] == ["failed", "skipped"]


@pytest.mark.asyncio
async def test_restart_resumes_a_running_row_from_its_unfinished_stage(lineup_home: Path) -> None:
    llm = ScriptedLLM(default=review_respond)
    ctx = await _kernel(lineup_home, llm)
    try:
        source_id = await _source(ctx)
        done = await analysis_worker(ctx).wait(source_id)
        claims = [n for n in done.nodes if n.type in ("contribution", "claim", "limitation",
                                                      "assumption")]  # fmt: skip
        stages = [done.stages[0], done.stages[1].model_copy(update={"status": "running"})]
        cut = done.model_copy(
            update={"status": "running", "stages": stages, "nodes": claims, "edges": [],
                    "finished_at": None}
        )  # fmt: skip
        await AnalysisStore(ctx).save(cut)

        fresh = AnalysisWorker(ctx)
        assert await fresh.start() == [source_id]
        await fresh.idle()
        resumed = await fresh.get(source_id)
    finally:
        await ctx.close()

    assert resumed.status == "done" and resumed.version == done.version
    assert len(resumed.nodes) == len(done.nodes)
    assert llm.count(kind="analysis_claims") == 1 and llm.count(kind="analysis_graph") == 2


@pytest.mark.asyncio
async def test_cloud_route_never_sees_a_confidential_source(lineup_home: Path) -> None:
    cloud = default_model_info("dyn/fast-model").model_copy(update={"locality": "cloud"})
    llm = ScriptedLLM(default=review_respond, models={"dyn/fast-model": cloud})
    ctx = await _kernel(lineup_home, llm)
    try:
        source_id = await _source(ctx)
        analysis = await analysis_worker(ctx).wait(source_id)  # no program cleared it
        answer = await _query(ctx, source_id, query="overview")
    finally:
        await ctx.close()

    assert llm.calls == [] and analysis.status == "done"
    assert [s.status for s in analysis.stages] == ["skipped", "skipped"]
    assert answer.data["available"] is False


@pytest.mark.asyncio
async def test_failed_source_ends_the_analysis_with_its_reason(lineup_home: Path) -> None:
    llm = ScriptedLLM(default=review_respond)
    ctx = await _kernel(lineup_home, llm)
    try:
        row = await ctx.sources.ingest_text("   ", title="blank")
        assert row.status == "failed"
        analysis = await analysis_worker(ctx).wait(row.source_id)
    finally:
        await ctx.close()

    assert analysis.status == "failed" and llm.calls == []
    assert analysis.error is not None and "failed to parse" in analysis.error


@pytest.mark.asyncio
async def test_batch_builds_the_analysis_before_its_panel(lineup_home: Path) -> None:
    llm = ScriptedLLM(default=review_respond)
    ctx = await _kernel(lineup_home, llm)
    seen: list[int] = []

    async def drive(_: KernelContext, __: str) -> tuple[str, str | None]:
        seen.append(llm.count(kind="analysis_graph"))
        return "completed", None

    try:
        batch = await create_batch(ctx, "adaptive_venue", [("p1", FIXTURE)], policy_ack=None,
                                   role="author")  # fmt: skip
        [item] = await run_batch(ctx, batch.batch_id, drive=drive)
    finally:
        await ctx.close()

    assert item.status == "completed", item.error
    assert seen == [1]


@pytest.mark.asyncio
async def test_panel_seats_get_the_tool_and_a_call_returns_span_markers(
    lineup_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_HOME", str(lineup_home))
    call = ToolCall(id="c1", name="review_graph_query", arguments={"query": "claim_evidence"})
    first = Rule(tags={"kind": "assess", "participant_id": "p_technical"}, tool_calls=[call],
                 times=1)  # fmt: skip
    llm = ScriptedLLM([first], default=review_respond)
    ctx = await _kernel(lineup_home, llm)
    try:
        await analysis_worker(ctx).wait(await _source(ctx))
        result = await review_file(ctx, FIXTURE, program_id="adaptive_venue", seed=3)
    finally:
        await ctx.close()

    assert result.status == "completed"
    offered = {
        (r.tags["kind"], r.tags.get("participant_id")): [t.name for t in r.tools]
        for r in llm.calls
        if r.tags["kind"] in ("assess", "synthesize") and "participant_id" in r.tags
        and (r.tools or r.tags["kind"] == "synthesize")
    }  # fmt: skip
    for pid in ("p_technical", "p_novelty", "p_clarity", "p_skeptic"):
        assert "review_graph_query" in offered["assess", pid]
    assert all("review_graph_query" not in tools for (kind, _), tools in offered.items()
               if kind == "synthesize")  # fmt: skip

    replies = [m.content for r in llm.calls for m in r.messages if m.role == "tool"]
    answer = json.loads(replies[0])
    assert answer["available"] is True and answer["count"] >= 1
    row = answer["results"][0]
    assert row["node"]["evidence"][0]["span"].startswith("⟦s")
    assert [e["node"]["type"] for e in row["evidence"]] == ["result"]
