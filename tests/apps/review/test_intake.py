"""Intake: compliance findings cite spans, pages come from locators, uploads reuse sources."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from apps.review.intake.compliance import check_compliance
from apps.review.manifest import ReviewApp
from apps.review.programs import VenueProfile
from protoneo.api.factory import create_app
from protoneo.core.spec import Locator, Span
from protoneo.llm.testing import ScriptedLLM
from protoneo.runtime.context import build_context
from protoneo.sources.parsers import parse
from protoneo.sources.verify import verify_quote

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_systems_paper.md"
PREFIX = "/api/v1/apps/review"
PLANTED = "Acknowledgments: we thank our lab at Northmere University for the cluster time."
VENUE = VenueProfile(name="Venue", page_limit=10, double_blind=True, references_need_link=True)


def _anonymized_with_ack() -> str:
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    body = "\n".join(lines[:2] + lines[5:])  # drop the author and affiliation lines
    return body.replace("## References", f"{PLANTED}\n\n## References")


@pytest.mark.asyncio
async def test_planted_acknowledgment_fails_anonymity_citing_its_span(lineup_home: Path) -> None:
    ctx = await build_context(lineup_home, ScriptedLLM(), lineup="synthetic", parse_fn=parse)
    try:
        row = await ctx.sources.ingest_text(_anonymized_with_ack(), title="paper")
        spans = await ctx.sources.spans(row.source_id)
    finally:
        await ctx.close()
    result = check_compliance("p", VENUE, [(row.source_id, spans)])

    anonymity = result.check("anonymity")
    assert anonymity.status == "fail" and "anonymity_leak" in result.flags
    [finding] = anonymity.findings
    span = next(s for s in spans if s.span_id == finding.span_id)
    assert PLANTED in span.text
    assert verify_quote(finding.quote, span) == "verified"
    # Every reference in the fixture lacks a DOI or link, and each finding cites its entry.
    references = result.check("references")
    assert references.status == "fail"
    by_id = {s.span_id: s for s in spans}
    assert all(f.quote in by_id[str(f.span_id)].text for f in references.findings)
    # The reference check reads references_need_link: off, the check does not apply.
    relaxed = VENUE.model_copy(update={"references_need_link": False})
    off = check_compliance("p", relaxed, [(row.source_id, spans)]).check("references")
    assert off.status == "not_applicable"


def _span(seq: int, text: str, page: int | None, path: list[str], kind: str = "paragraph") -> Span:
    return Span(source_id="src_x", span_id=f"src_x:{seq:05d}", seq=seq, kind=kind,
                locator=Locator(page=page, section_path=path), text=text)  # fmt: skip


def _paged_paper() -> list[Span]:
    """Body text on pages 1 to 10, then two pages of references."""
    spans = [_span(0, "# Title", 1, ["Title"], "heading")]
    spans += [_span(i, f"Body text on page {i}.", i, ["Intro"]) for i in range(1, 11)]
    spans.append(_span(11, "# References", 10, ["References"], "heading"))
    spans += [
        _span(12 + i, f"A. Author, 'Work {i},' 2020, https://doi.org/10.1/{i}", 11 + i // 2,
              ["References"], "list")
        for i in range(4)
    ]  # fmt: skip
    return spans


def test_page_limit_reads_pdf_page_locators() -> None:
    spans = _paged_paper()
    excluded = check_compliance("p", VENUE, [("src_x", spans)])
    assert excluded.pages == 10 and excluded.check("page_limit").status == "pass"

    counted = VENUE.model_copy(update={"references_count_toward_limit": True})
    result = check_compliance("p", counted, [("src_x", spans)])
    page_limit = result.check("page_limit")
    assert result.pages == 12 and page_limit.status == "fail"
    assert "over_page_limit" in result.flags
    past = [f for f in page_limit.findings if "past the 10-page limit" in f.note]
    assert [f.span_id for f in past] == ["src_x:00012"]


def test_page_limit_estimates_words_without_locators() -> None:
    spans = [_span(0, "# Title", None, ["Title"], "heading")]
    spans += [_span(i, " ".join(["word"] * 1000), None, ["Body"]) for i in range(1, 10)]
    result = check_compliance("p", VENUE, [("src_x", spans)])
    page_limit = result.check("page_limit")
    assert result.pages is None and result.words == 9000
    assert page_limit.status == "fail" and "estimate" in page_limit.detail
    short = check_compliance("p", VENUE, [("src_x", spans[:5])])
    assert short.check("page_limit").status == "pass"


async def _ready(client: httpx.AsyncClient, submission_id: str) -> dict[str, object]:
    for _ in range(200):
        view = (await client.get(f"{PREFIX}/submissions/{submission_id}")).json()
        if view["compliance"] is not None:
            return dict(view)
        await asyncio.sleep(0.02)
    raise AssertionError(f"submission {submission_id} never became ready")


@pytest.mark.asyncio
async def test_uploading_the_same_file_twice_reuses_the_source(lineup_home: Path) -> None:
    review = ReviewApp()
    ctx = await build_context(lineup_home, ScriptedLLM(), manifests=[review.manifest()],
                              lineup="synthetic", parse_fn=parse)  # fmt: skip
    app = create_app(ctx, [], token="t", legacy=False, cors_origins=[])
    data = FIXTURE.read_bytes()
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer t"},
            ) as client:  # fmt: skip
                made = []
                for _ in range(2):
                    files = {"files": ("paper.md", data, "text/markdown")}
                    resp = await client.post(f"{PREFIX}/programs/adaptive_venue/submissions",
                                             files=files)  # fmt: skip
                    assert resp.status_code == 201, resp.text
                    made.append(resp.json()["submission"])
                view = await _ready(client, made[1]["submission_id"])
                checks = await client.get(
                    f"{PREFIX}/submissions/{made[1]['submission_id']}/compliance"
                )
                sources = await ctx.store.sources.list()
    finally:
        await ctx.close()
    assert made[0]["source_ids"] == made[1]["source_ids"]
    assert made[0]["submission_id"] != made[1]["submission_id"]
    assert [s.source_id for s in sources] == made[0]["source_ids"]
    assert view["compliance"] == checks.json()
