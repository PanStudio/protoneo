"""Aids never turn a plausible definition or structural guess into verified evidence."""

from __future__ import annotations

from pathlib import Path

import pytest

from protoneo.core.errors import Conflict
from protoneo.core.spec import Locator, Span
from protoneo.sources.aids.build import build_aids
from protoneo.sources.aids.excerpts import excerpts
from protoneo.sources.aids.service import SourceAidsService, cache_key
from protoneo.sources.parsers import parse
from protoneo.sources.service import SourceService
from protoneo.sources.verify import unsupported_numbers
from protoneo.store import Store


def span(seq: int, text: str, kind: str = "paragraph", path: list[str] | None = None) -> Span:
    return Span(
        source_id="src",
        span_id=f"src:{seq:05}",
        seq=seq,
        text=text,
        kind=kind,
        locator=Locator(page=1, section_path=path or []),
    )


def test_definitions_are_exact_and_undefined_symbols_are_not_filled() -> None:
    inputs = [
        span(0, "# Method", "heading"),
        span(1, "Let x be the arrival rate. The rate is not 100 ms."),
        span(2, "In another scope, where x is the service rate, no conversion is implied."),
        span(3, "We define back pressure as delaying arrivals, not discarding them."),
        span(4, "The system uses remote direct memory access (RDMA)."),
        span(5, "[Equation] W = max(e_i) - min(s_i). (1)", "equation"),
        span(6, "The variable z appears without a definition."),
        span(7, "[Figure description] Let q be the capacity.", "figure"),
        span(8, "The timeout is bounded, where I is the cadence, with a 100 ms floor."),
        span(9, "In this scope, where z is not a defined variable."),
        span(10, "The host's last level caches (LLC), non-volatile memory (NVM)."),
        span(11, "It keeps last-level buffers (LLB)."),
    ]
    aids = build_aids("src", "hash", inputs)
    assert [n.term for n in aids.notation].count("x") == 2
    assert "z" not in {n.term for n in aids.notation}
    assert "q" not in {n.term for n in aids.notation}
    assert aids.glossary[0].meaning == "delaying arrivals, not discarding them."
    assert aids.glossary[1].meaning == "remote direct memory access"
    expanded = [g.meaning for g in aids.glossary[2:]]
    assert expanded == ["last level caches", "non-volatile memory", "last-level buffers"]
    assert next(n for n in aids.notation if n.term == "W").citation.origin == "machine_description"
    cadence = next(n for n in aids.notation if n.term == "I")
    assert cadence.meaning == "the cadence"
    assert cadence.citation.quote == inputs[8].text
    by_id = {s.span_id: s for s in inputs}
    for aid in [*aids.notation, *aids.glossary]:
        cite = aid.citation
        assert cite.quote == by_id[cite.span_id].text[cite.start : cite.end]
        assert cite.status == "verified"
        assert not unsupported_numbers(aid.meaning, [cite.quote])


def test_abbreviations_in_mixed_case_plural_hyphenated_and_heading_forms() -> None:
    inputs = [
        span(0, "We investigate whether Large Language Models (LLMs) can help."),
        span(1, "An environment for modeling-and-simulation (ModSim) campaigns."),
        span(2, "Efforts such as the American Science Cloud (AmSC) [5], exist."),
        span(3, "Each core has 16 hardware execution units (EUs) to process."),
        span(4, "It keeps a compact product-quantized (PQ) copy in memory."),
        span(5, "## C. Neural-Architecture Search (NAS)", "heading"),
        span(6, "Table I reports the bandwidth (BW) to memory."),
        span(7, "WE SHOW THE MEAN (MEAN) AND ITS RANGE.", "caption"),
        span(8, "The study (Fig) and the trend (Ab) are not abbreviations."),
    ]
    found = {g.term: g.meaning for g in build_aids("src", "hash", inputs).glossary}
    assert found == {
        "LLMs": "Large Language Models",
        "ModSim": "modeling-and-simulation",
        "AmSC": "American Science Cloud",
        "EUs": "execution units",
        "PQ": "product-quantized",
        "NAS": "Neural-Architecture Search",
        "BW": "bandwidth",
    }


def test_structure_keeps_split_provenance_and_marks_inferred_reference_numbers() -> None:
    refs = ["References"]
    inputs = [
        span(0, "# Results", "heading"),
        span(1, "This does not reduce latency by 1.5 ms. Later text cites [1]-[2]."),
        span(2, "| size | rate |\n| 100 | 200 |", "table"),
        span(3, "# TABLE I", "heading"),
        span(4, "MEASURED RATES", "caption"),
        span(5, "# References", "heading", refs),
        span(6, "[1] A. Name, A long title that continues", "list", refs),
        span(7, "on another line, 2020.", "paragraph", refs),
        span(8, "B. Other, Another long title, 2021.", "list", refs),
    ]
    aids = build_aids("src", "hash", inputs)
    assert aids.sections[0].excerpt.quote == "This does not reduce latency by 1.5 ms."
    assert aids.objects[0].association == "heuristic"
    assert [c.span_id for c in aids.objects[0].caption] == ["src:00003", "src:00004"]
    assert aids.references[0].resolution == "explicit"
    assert {c.span_id for c in aids.references[0].citations} == {"src:00006", "src:00007"}
    assert aids.references[0].mentions[0].quote == "[1]-[2]"
    assert aids.references[1].resolution == "inferred"
    assert aids.references[1].reference.number_inferred


def test_long_excerpts_are_lossless_and_duplicate_reference_numbers_are_ambiguous() -> None:
    long = span(0, ("No omission or negation loss. " * 70).rstrip())
    chunks = excerpts(long)
    assert "".join(c.quote for c in chunks) == long.text
    assert all(c.end - c.start <= 600 and c.status == "verified" for c in chunks)
    inputs = [
        span(0, "A statement cites [1]."),
        span(1, "[1] A. Name, First long enough title, 2020.", "reference"),
        span(2, "[1] B. Name, A different long title, 2021.", "reference"),
    ]
    assert all(r.resolution == "ambiguous" for r in build_aids("src", "h", inputs).references)
    numbered = [
        span(0, "[1] A. Name, An entry with no final punctuation", "reference"),
        span(1, "[2] B. Name, A distinct entry, 2021.", "paragraph", ["References"]),
    ]
    refs = build_aids("src", "h", numbered).references
    assert [r.reference.number for r in refs] == [1, 2]
    assert [r.reference.span_ids for r in refs] == [["src:00000"], ["src:00001"]]


async def test_cache_survives_a_new_service_and_preserves_source_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = await Store.open(tmp_path / "source.db")
    sources = SourceService(store, parse_fn=parse)
    try:
        row = await sources.ingest_text("# Method\n\nLet x be the rate.", title="Synthetic")
        before = dict(row.meta)
        first = await sources.aids(row.source_id)
        saved = await sources.get(row.source_id)
        assert {k: v for k, v in saved.meta.items() if k != "aids_cache"} == before
        assert saved.meta["aids_cache"]["key"] == cache_key(saved)

        async def no_spans(*args: object, **kwargs: object) -> None:
            raise AssertionError("a persistent cache hit must not reread all spans")

        monkeypatch.setattr(store.spans, "list", no_spans)
        second = await SourceAidsService(store).get(row.source_id)
        assert second == first
        async with store.tx() as tx:
            await store.sources.update_status(tx, row.source_id, "parsing")
        with pytest.raises(Conflict):
            await sources.aids(row.source_id)
        changed = saved.__class__(**{**vars(saved), "parser_version": "changed"})
        assert cache_key(changed) != cache_key(saved)
    finally:
        await sources.close()
        await store.close()
