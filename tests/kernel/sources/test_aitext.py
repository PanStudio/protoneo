"""The AI-text hint: a style-pattern signal from recurring patterns, AI-use statements
reported apart from it, computed once when the source is parsed."""

from __future__ import annotations

from pathlib import Path

import pytest

from protoneo.core.aitext import AiTextReport
from protoneo.core.spec import Locator, Span
from protoneo.sources.aitext import STYLE_CEILING, analyze, analyze_text
from protoneo.sources.aitext.service import AiTextService
from protoneo.sources.parsers import parse
from protoneo.sources.service import SourceService
from protoneo.store import Store

FILLER = (
    "We measure the latency of the allocator on each node and report the median of ten runs. "
    "The second experiment varies the page size while holding the working set fixed, and the "
    "third repeats both on a loaded system so that contention shows in the tail. "
)
SLOP = (
    "Notably, this pivotal result underscores the intricate landscape; it is worth noting "
    "that it plays a crucial role, not as a detail but as a design choice. Overall, the "
    "findings showcase a seamless path: taken together, they delve into the realm of "
    "memory, making the cost explicit. Importantly, this matters rather than distracts. "
)


def _span(seq: int, text: str, path: list[str], kind: str = "paragraph") -> Span:
    return Span(source_id="src_x", span_id=f"src_x:{seq:05d}", seq=seq, kind=kind,
                locator=Locator(page=1 + seq // 10, section_path=path), text=text)  # fmt: skip


def _paper(*extra: tuple[str, list[str]]) -> list[Span]:
    spans = [
        _span(0, "# A Study of Allocators", ["A Study of Allocators"], "heading"),
        _span(1, "# Abstract", ["Abstract"], "heading"),
        _span(2, "We study allocators.", ["Abstract"]),
        _span(3, "# I. Introduction", ["I. Introduction"], "heading"),
    ]
    spans += [_span(4 + i, FILLER * 3, ["I. Introduction"]) for i in range(8)]
    spans += [_span(20 + i, text, path) for i, (text, path) in enumerate(extra)]
    return spans


def test_a_copyediting_statement_is_declared_apart_and_leaves_the_signal_to_style() -> None:
    ack = "Claude assisted with drafting and editing; the authors reviewed all text."
    spans = _paper((ack, ["Acknowledgments"]))
    report = analyze(spans, "src_x")
    plain = analyze(_paper(), "src_x")
    assert report.basis == "style" and report.band == plain.band != "ai_stated"
    assert report.likelihood == report.style_likelihood == plain.likelihood
    assert report.confidence == plain.confidence
    assert report.disclosure.disclosed and report.disclosure.vendors == ["Anthropic"]
    [statement] = report.disclosure.statements
    assert statement.span_id == spans[-1].span_id and statement.quote in spans[-1].text
    assert statement.scopes == ["text"]


def test_a_code_only_statement_is_reported_but_leaves_the_estimate_to_style() -> None:
    ack = "Generative AI (GitHub Copilot) assisted debugging; the authors reviewed all text."
    report = analyze(_paper((ack, ["Acknowledgment"])))
    assert report.basis == "style" and report.band == "human_typical"
    assert report.disclosure.disclosed and report.disclosure.scopes == ["code"]
    assert report.disclosure.vendors == ["GitHub"]


def test_a_paper_about_llms_is_not_an_ai_use_statement() -> None:
    body = "GPT-4 was used to predict the runtime, and Llama refined its estimate each round."
    report = analyze(_paper((body, ["IV. Evaluation"])))
    assert report.disclosure.statements == [] and "No AI-use statement" in report.summary


def test_patterns_recurring_in_every_section_score_higher_than_in_one() -> None:
    titles = [f"{n}. Results" for n in ("II", "III", "IV", "V", "VI", "VII")]
    spread = analyze(_paper(*[(SLOP * 3, [t]) for t in titles]))
    one = analyze(_paper(*[(SLOP * 3, ["II. Results"]) for _ in titles]))
    plain = analyze(_paper())
    assert spread.sections_recurring > one.sections_recurring
    assert plain.likelihood < one.likelihood < spread.likelihood <= STYLE_CEILING
    assert spread.band == "ai_typical" and spread.confidence != "high"
    vocabulary = next(s for s in spread.signals if s.name == "vocabulary")
    assert vocabulary.strength == 1 and vocabulary.examples
    hot = {s.title: s.likelihood for s in spread.sections}
    assert (hot["II. Results"] or 0) > (hot["I. Introduction"] or 0)
    assert spread.passages and "pivotal" in spread.passages[0].markers
    assert plain.passages == []


def test_pasted_text_is_estimated_by_section_without_a_front_matter() -> None:
    text = "# Method\n\n" + (SLOP * 4) + "\n\n# Results\n\n" + (FILLER * 4)
    report = analyze_text(text)
    assert report.source_id is None
    assert [s.title for s in report.sections] == ["Method", "Results"]
    method, results = report.sections
    assert (method.likelihood or 0) > (results.likelihood or 0)
    assert report.limits[0].startswith("Under 1,500 words")


async def test_the_estimate_is_computed_at_parse_and_read_from_its_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = await Store.open(tmp_path / "source.db")
    sources = SourceService(store, parse_fn=parse)
    try:
        row = await sources.ingest_text("# Method\n\n" + FILLER * 4, title="Synthetic")
        assert "ai_text_cache" in (await sources.get(row.source_id)).meta

        async def no_spans(*args: object, **kwargs: object) -> None:
            raise AssertionError("a cached estimate must not reread the spans")

        monkeypatch.setattr(store.spans, "list", no_spans)
        report = await AiTextService(store).get(row.source_id)
        assert report.source_id == row.source_id and report.band == "human_typical"
    finally:
        await sources.close()
        await store.close()


async def test_a_report_from_an_earlier_version_still_loads_but_is_recomputed(
    tmp_path: Path,
) -> None:
    store = await Store.open(tmp_path / "source.db")
    sources = SourceService(store, parse_fn=parse)
    try:
        row = await sources.ingest_text("# Method\n\n" + FILLER * 4, title="Synthetic")
        current = await AiTextService(store).get(row.source_id)
        old = current.model_copy(
            update={"version": "patterns-3", "likelihood": 90, "confidence": "high",
                    "band": "ai_stated", "basis": "statement"}
        )  # fmt: skip
        data = old.model_dump_json().encode()
        assert AiTextReport.model_validate_json(data).band == "ai_stated"
        async with store.tx() as tx:
            artifact = await store.artifacts.put(tx, data, "application/json")
            await store.sources.set_derived_cache(
                tx, row.source_id, "ai_text_cache", "0" * 64, artifact
            )
        again = await AiTextService(store).get(row.source_id)
        assert again == current and again.basis == "style"
    finally:
        await sources.close()
        await store.close()
