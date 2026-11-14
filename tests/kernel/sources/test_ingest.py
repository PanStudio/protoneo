"""Source ingest (S1.05): Markdown segmentation, dedupe, status and events, search."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from protoneo.sources.parsers import IngestOptions, ParseRequest
from protoneo.sources.segment import SPAN_SEPARATOR, segment_docling, segment_markdown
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


class _Box(SimpleNamespace):
    def to_top_left_origin(self, page_height: float) -> _Box:
        return self


def _docling_page(*items: tuple[str, str, tuple[float, float, float, float]]) -> Any:
    """A one-page Docling document whose body reads ``items`` in this order."""

    def item(label: str, text: str, box: tuple[float, float, float, float]) -> Any:
        bbox = _Box(l=box[0], t=box[1], r=box[2], b=box[3])
        return SimpleNamespace(label=label, text=text, prov=[SimpleNamespace(page_no=5, bbox=bbox)])

    size = SimpleNamespace(width=612.0, height=792.0)
    body = [item(*i) for i in items]
    return SimpleNamespace(
        pages={5: SimpleNamespace(size=size)}, iterate_items=lambda: ((i, 0) for i in body)
    )


def test_a_heading_read_after_its_own_column_goes_back_above_it() -> None:
    # PaperT p. 5: Docling read the centred "V. RESULTS" after the left column's
    # A., B. and C. under it, so they fell under IV. The right column stays put.
    doc = _docling_page(
        ("section_header", "IV. EVALUATION METHODOLOGY", (365.3, 471.4, 510.3, 480.0)),
        ("text", "intervals as descriptive.", (49.0, 148.5, 144.1, 157.0)),
        ("section_header", "A. Bounded acquisition", (49.0, 184.0, 145.7, 192.6)),
        ("text", "Across 2,000 cycles of the July build", (48.6, 199.8, 301.8, 292.0)),
        ("section_header", "B. Cadence determines visibility", (49.0, 303.1, 230.6, 311.7)),
        ("text", "At 500 ms, the detector caught all 30", (49.0, 318.9, 301.4, 435.0)),
        ("section_header", "V. RESULTS", (148.3, 168.3, 200.7, 176.9)),
        ("text", "Why adapt. Combining the two results", (312.0, 100.0, 564.8, 228.5)),
    )
    segments = segment_docling(doc)
    assert [s.text.lstrip("# ")[:12] for s in segments] == [
        "IV. EVALUATI", "intervals as", "V. RESULTS", "A. Bounded a", "Across 2,000",
        "B. Cadence d", "At 500 ms, t", "Why adapt. C",
    ]  # fmt: skip
    assert segments[4].locator.section_path[-2:] == ["V. RESULTS", "A. Bounded acquisition"]


def test_a_ninth_lettered_subsection_is_no_roman_section() -> None:
    full = (48.0, 0.0, 564.0, 9.0)
    titles = ["Design", "A. First", "H. Eighth", "I. Ninth"]
    doc = _docling_page(*[("section_header", t, full) for t in titles])
    depths = [s.text.split(" ", 1)[0] for s in segment_docling(doc)]
    assert depths == ["#", "##", "##", "##"]
