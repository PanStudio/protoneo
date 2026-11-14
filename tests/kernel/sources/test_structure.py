"""Source structure (D-30): a pure function of spans, with every id anchored to one."""

from __future__ import annotations

from protoneo.core.spec import Locator, Span
from protoneo.core.structure import ObjectEntry, SourceStructure
from protoneo.sources.structure import build_structure

_REFS = ["References"]
_TOTAL_REFS = 4


def _spans(*items: tuple[str, str, int, list[str]]) -> list[Span]:
    return [
        Span(
            source_id="src", span_id=f"src:{seq:05d}", seq=seq, kind=kind, text=text,
            locator=Locator(page=page, bbox=(1, 2, 3, 4), section_path=path),
        )
        for seq, (kind, text, page, path) in enumerate(items)
    ]  # fmt: skip


SPANS = _spans(
    ("heading", "# Title of the work", 1, ["Title of the work"]),
    ("paragraph", "On [1] and [3, 4]; Fig. 1 and Table II say so, as Eq. (2) does.", 1, []),
    ("figure", "[Figure description] A line chart.", 1, []),
    ("caption", "Fig. 1. Throughput over time.", 1, []),
    ("figure", "[Figure not described]", 2, []),
    ("caption", "Figure 2: Latency.", 2, []),
    ("caption", "Fig. 3. A figure the parse lost.", 2, []),
    ("table", "| a |\n| 1 |", 3, []),
    ("heading", "# TABLE II", 3, ["TABLE II"]),
    ("caption", "THE TITLE OF THE TABLE", 3, ["TABLE II"]),
    ("equation", "x = y (2)", 3, []),
    ("equation", "[Equation not decoded]", 3, []),
    ("paragraph", "Table II and Figure 2 again, and the missing [9], and [5]-[6].", 4, []),
    ("heading", "# References", 5, _REFS),
    ("list", "A. One, 'A title,' in Proc. X, 2019, doi: 10.1145/1234567.7654321.", 5, _REFS),
    ("list", "B. Two. (2020) A page. Accessed: 2026-01-01. See: https://x.org/a/ b.html", 5, _REFS),
    ("list", "C. Three, 'A title with no year or link at all, long enough.'", 5, _REFS),
    ("list", "D. Four, short entry", 5, _REFS),
)  # fmt: skip


def _by_label(structure: SourceStructure) -> dict[str, ObjectEntry]:
    return {o.label: o for o in structure.objects}


def test_objects_pair_with_captions_and_name_their_mentions() -> None:
    structure = build_structure("src", SPANS, {"src:00002"})
    objects = _by_label(structure)
    fig1 = objects["Fig. 1"]
    assert (fig1.span_id, fig1.caption_span_id) == ("src:00002", "src:00003")
    assert fig1.status == "described" and fig1.has_crop and fig1.mentions == ["src:00001"]
    fig2 = objects["Fig. 2"]
    assert fig2.span_id == "src:00004" and fig2.status == "not_described" and not fig2.has_crop
    assert fig2.mentions == ["src:00012"]
    lost = objects["Fig. 3"]
    assert lost.span_id is None and lost.page == 2 and lost.caption_span_id == "src:00006"
    table = objects["Table II"]
    assert table.span_id == "src:00007" and table.status == "parsed"
    assert table.caption == "TABLE II. THE TITLE OF THE TABLE"
    assert table.mentions == ["src:00001", "src:00012"]
    assert objects["Eq. (2)"].status == "decoded" and objects["Eq. (2)"].mentions == ["src:00001"]
    assert objects["Equation on page 3"].status == "not_decoded"


def test_a_table_label_printed_as_a_heading_leaves_the_outline() -> None:
    structure = build_structure("src", SPANS)
    assert [h.title for h in structure.outline] == ["Title of the work", "References"]


def test_references_number_resolve_and_flag() -> None:
    structure = build_structure("src", SPANS)
    refs = {r.number: r for r in structure.references}
    assert sorted(refs) == list(range(1, _TOTAL_REFS + 1))
    assert refs[1].doi == "10.1145/1234567.7654321" and refs[1].year == 2019
    assert refs[1].cited_by == ["src:00001"] and refs[1].flags == []
    assert refs[2].url == "https://x.org/a/b.html" and refs[2].year == 2020
    assert refs[2].flags == ["never_cited"] and refs[2].cited_by == []
    assert refs[3].flags == ["no_identifier", "no_year"]
    assert refs[4].flags == ["no_identifier", "no_year", "unparsed"]
    assert {(d.span_id, d.marker) for d in structure.dangling_markers} == {
        ("src:00012", "[9]"), ("src:00012", "[5]"), ("src:00012", "[6]"),
    }  # fmt: skip


def test_never_cited_needs_numeric_markers_in_the_text() -> None:
    spans = _spans(
        ("heading", "# Bibliography", 1, ["Bibliography"]),
        ("list", "A. One, 'A long enough title,' 2019, https://x.org/a", 1, ["Bibliography"]),
    )
    assert build_structure("src", spans).references[0].flags == []


def test_every_span_id_in_the_output_exists_in_the_input() -> None:
    known = {s.span_id for s in SPANS}
    structure = build_structure("src", SPANS)
    ids = {h.span_id for h in structure.outline}
    for obj in structure.objects:
        ids |= {i for i in (obj.span_id, obj.caption_span_id) if i} | set(obj.mentions)
    for ref in structure.references:
        ids |= {ref.span_id} | set(ref.cited_by)
    ids |= {d.span_id for d in structure.dangling_markers}
    assert ids <= known


def test_numbered_headings_take_their_depth_from_the_number() -> None:
    titles = [
        ("# The title", 1), ("## I. INTRODUCTION", 2), ("# II. BACKGROUND", 1),
        ("## A. First", 2), ("## B. Second", 1), ("### 1) Detail", 2), ("## C. Third", 1),
        ("## III. METHOD", 2), ("## V. A letter after a jump", 1), ("## IV. RESULTS", 2),
        ("## V. DISCUSSION", 2), ("## Run-in head", 3), ("## REFERENCES", 2),
    ]  # fmt: skip
    spans = _spans(*((("heading", t, 1, ["x"] * d)) for t, d in titles))
    depths = [h.depth for h in build_structure("src", spans).outline]
    assert depths == [1, 1, 1, 2, 2, 3, 2, 1, 2, 1, 1, 2, 1]


def test_a_reference_split_across_columns_keeps_its_number_and_the_stray_its_row() -> None:
    """IEEE page: [2] ends a column and goes on at the next one's top; [4] was read between."""
    rows = [
        ("A. One, 'First,' 2020.", (49, 330, 301, 360)),
        ("D. Quinn and M. Alian, 'Accelerating retrieval,'", (49, 368, 301, 383)),
        ("'BFQ (Budget Fair Queueing),' https://kernel.org/bfq. html, 2025.", (49, 385, 301, 401)),
        ("in Proceedings of ASPLOS '25. ACM, 2025, p. 15-32.", (330, 54, 564, 96)),
        ("H. Zhang and B. Cui, 'Experimental Analysis,' 2023.", (312, 101, 564, 134)),
        ("J. Corbet, 'Two new schedulers,' https://lwn.net/A/1, 2017.", (312, 384, 563, 400)),
    ]  # fmt: skip
    spans = [
        Span(source_id="src", span_id="src:00000", seq=0, kind="heading", text="# References",
             locator=Locator(page=2, section_path=_REFS)),
        *(
            Span(source_id="src", span_id=f"src:{i + 1:05d}", seq=i + 1, kind="list", text=text,
                 locator=Locator(page=2, bbox=box, section_path=_REFS))
            for i, (text, box) in enumerate(rows)
        ),
    ]  # fmt: skip
    refs = {r.number: r for r in build_structure("src", spans).references}
    assert {n: r.text.split(",")[0] for n, r in refs.items()} == {
        1: "A. One", 2: "D. Quinn and M. Alian", 3: "H. Zhang and B. Cui",
        4: "'BFQ (Budget Fair Queueing)", 5: "J. Corbet",
    }  # fmt: skip
    assert refs[2].span_ids == ["src:00002", "src:00004"] and "ASPLOS" in refs[2].text
    assert refs[2].year == 2025
