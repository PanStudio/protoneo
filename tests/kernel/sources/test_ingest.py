"""Source ingest (S1.05): Markdown segmentation, dedupe, status and events, search."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from protoneo.sources.parsers import IngestOptions, ParseRequest
from protoneo.sources.segment import SPAN_SEPARATOR, segment_markdown
from protoneo.sources.service import SourceService
from protoneo.store import Store

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "sources"
SYSTEMS = FIXTURES / "synthetic_systems_paper.md"
PROPOSAL = FIXTURES / "synthetic_proposal.md"


def _nonspace(text: str) -> Counter[str]:
    return Counter(ch for ch in text if not ch.isspace())


async def test_markdown_fixture_spans_cover_the_source(store: Store, counting_parser: Any) -> None:
    service = SourceService(store, parse_fn=counting_parser)
    row = await service.ingest_file(SYSTEMS)
    assert row.status == "ready" and row.kind == "document" and row.parser == "markdown"
    spans = await service.spans(row.source_id)

    original = _nonspace(SYSTEMS.read_text(encoding="utf-8"))
    missing = original - _nonspace("".join(s.text for s in spans))
    assert sum(missing.values()) <= 0.01 * sum(original.values())

    tables = [s for s in spans if s.kind == "table"]
    assert [t.text.splitlines()[0] for t in tables] == [
        "| Nodes | Baseline (GB/s) | Quillstone (GB/s) | Speedup |",
        "| File size | Baseline latency (ms) | Quillstone latency (ms) "
        "| Baseline (files/s) | Quillstone (files/s) |",
    ]
    assert tables[0].locator.section_path[-1] == "5.2 Checkpoint throughput"
    assert spans[5].span_id == f"{row.source_id}:00005"

    markdown = await service.markdown(row.source_id)
    assert markdown == SPAN_SEPARATOR.join(s.text for s in spans)
    for span in spans:
        assert markdown[span.locator.char_start : span.locator.char_end] == span.text
    assert row.title.startswith("Quillstone: Client-Side")
    assert row.meta["bbox_coverage"] == 0.0 and row.meta["span_count"] == len(spans)


async def test_reingest_returns_the_same_source_without_parsing(
    store: Store, counting_parser: Any
) -> None:
    service = SourceService(store, parse_fn=counting_parser)
    first = await service.ingest_file(SYSTEMS)
    again = await service.ingest_text(SYSTEMS.read_text(encoding="utf-8"), title="copy")
    assert again.source_id == first.source_id
    assert len(counting_parser.calls) == 1

    other = await service.ingest_file(SYSTEMS, IngestOptions(fast=True))
    assert other.source_id != first.source_id
    assert len(counting_parser.calls) == 2


def test_options_hash() -> None:
    # Pinned: sources ingested with no options must keep deduplicating across releases.
    assert IngestOptions().parse_options_hash() == (
        "97f83cdf5680baccec74b35af35d1643164ff779822a5283e5f16558bc2bafb5"
    )
    vlm = {"route": "dyn/vision", "prompt_version": "1"}
    base = IngestOptions(vlm=vlm)
    assert base.parse_options_hash() != IngestOptions().parse_options_hash()
    assert base.parse_options_hash() == IngestOptions(vlm=vlm, title="x").parse_options_hash()
    assert base.parse_options_hash() != IngestOptions(vlm=vlm, fast=True).parse_options_hash()


async def test_search_ranks_the_matching_span_first(store: Store, counting_parser: Any) -> None:
    service = SourceService(store, parse_fn=counting_parser)
    systems = await service.ingest_file(SYSTEMS)
    proposal = await service.ingest_file(PROPOSAL)
    hits = await service.search([systems.source_id, proposal.source_id], "variance")
    assert hits and hits[0].source_id == proposal.source_id
    assert "variance" in hits[0].text
    assert hits[0].span_id.startswith(f"{proposal.source_id}:")


async def test_failure_then_retry_keeps_the_source_id(store: Store, counting_parser: Any) -> None:
    events: list[tuple[str, dict[str, Any]]] = []
    broken = True

    def flaky(request: ParseRequest) -> Any:
        if broken:
            raise RuntimeError("parser crashed")
        return counting_parser(request)

    service = SourceService(store, parse_fn=flaky, on_event=lambda t, d: events.append((t, d)))
    failed = await service.ingest_text("# Title\n\nBody text.", title="note")
    assert failed.status == "failed" and "parser crashed" in (failed.error or "")
    broken = False
    ready = await service.ingest_text("# Title\n\nBody text.", title="note")
    assert ready.source_id == failed.source_id and ready.status == "ready"
    assert ready.error is None and ready.title == "Title"
    assert [t for t, _ in events] == ["source_failed", "source_ready"]
    assert events[1][1]["span_count"] == 2


async def test_summary_outline_follows_heading_depth(store: Store, counting_parser: Any) -> None:
    service = SourceService(store, parse_fn=counting_parser)
    row = await service.ingest_file(SYSTEMS)
    summary = await service.summary(row.source_id)
    titles = {entry.title: entry.depth for entry in summary.outline}
    assert titles["3. Design"] == 2 and titles["3.1 Interception"] == 3
    assert summary.span_count == row.meta["span_count"]


def test_markdown_block_kinds() -> None:
    text = (
        "# Top\n\nIntro line one\ncontinues here.\n\n## Part\n\n- first item\n  wrapped\n"
        "- second item\n\n```python\nx = 1\n\ny = 2\n```\n\n$$\na + b\n$$\n\n"
        "Table 3: Caption text.\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n"
    )
    segments = segment_markdown(text)
    assert [s.kind for s in segments] == [
        "heading", "paragraph", "heading", "list", "list", "code", "equation", "caption", "table",
    ]
    assert segments[3].text == "- first item\n  wrapped"
    assert segments[5].text == "```python\nx = 1\n\ny = 2\n```"
    assert segments[4].locator.section_path == ["Top", "Part"]
