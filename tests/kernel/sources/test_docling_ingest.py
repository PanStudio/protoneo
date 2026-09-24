"""A generated 2-page PDF through Docling in the service's worker process keeps page locators.

The layout and table models must already be in the local Hugging Face cache.
The test forces offline mode, which the spawned worker inherits, so Docling
cannot download anything; without the cached models it skips.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from protoneo.sources.service import SourceService
from protoneo.store import Store

MODEL_REPOS = ("docling-project/docling-layout-heron", "docling-project/docling-models")


def _models_cached() -> bool:
    from huggingface_hub import constants

    cache = Path(constants.HF_HUB_CACHE)
    return all((cache / f"models--{repo.replace('/', '--')}").is_dir() for repo in MODEL_REPOS)


def _make_pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table

    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    story = [
        Paragraph("1. Introduction", styles["Heading1"]),
        Paragraph("Checkpoint writes are small and unaligned on shared clusters. " * 4, body),
        Paragraph("Table 1: Aggregate throughput.", body),
        Table([["Nodes", "Baseline", "Aggregated"], ["8", "6.1", "11.9"], ["64", "41.2", "98.7"]]),
        PageBreak(),
        Paragraph("2. Evaluation", styles["Heading1"]),
        Paragraph("The flush daemon drains merged extents to the file system. " * 4, body),
    ]
    SimpleDocTemplate(str(path), pagesize=letter).build(story)


@pytest.mark.slow
@pytest.mark.skipif(not _models_cached(), reason="Docling models are not in the local HF cache")
async def test_pdf_spans_carry_page_locators(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    pdf = tmp_path / "two_pages.pdf"
    _make_pdf(pdf)
    service = SourceService(store)
    try:
        row = await service.ingest_file(pdf)
    finally:
        await service.close()
    assert row.status == "ready", row.error
    spans = await service.spans(row.source_id)
    assert {s.locator.page for s in spans} == {1, 2}
    assert row.meta["bbox_coverage"] > 0.9 and row.meta["page_range"] == [1, 2]
    table = next(s for s in spans if s.kind == "table")
    assert table.locator.page == 1 and "41.2" in table.text
    heading = next(s for s in spans if s.text == "# 2. Evaluation")
    assert heading.locator.page == 2 and heading.locator.bbox is not None
