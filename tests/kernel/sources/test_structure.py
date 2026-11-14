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


def _placed(*items: tuple[str, str, int, tuple[float, float, float, float]]) -> list[Span]:
    return [
        Span(
            source_id="src", span_id=f"src:{seq:05d}", seq=seq, kind=kind, text=text,
            locator=Locator(page=page, bbox=bbox),
        )
        for seq, (kind, text, page, bbox) in enumerate(items)
    ]  # fmt: skip


def test_captions_pair_with_the_object_beside_them_on_the_page() -> None:
    # Three tables captioned above their bodies (PaperT p7): in reading order each
    # caption is as near the table before it as its own.
    tables = _placed(
        ("caption", "TABLE VI", 7, (288, 54, 324, 61)),
        ("caption", "PERSISTENCE BOUNDARY LATENCY", 7, (49, 63, 563, 70)),
        ("table", "| LDMS | 138.3 |", 7, (128, 86, 484, 152)),
        ("caption", "TABLE VII", 7, (287, 170, 325, 176)),
        ("caption", "COLLECTOR OPTIMIZATION PROFILES", 7, (49, 179, 563, 194)),
        ("table", "| agent | 1.2 |", 7, (48, 204, 564, 315)),
        ("caption", "TABLE VIII", 7, (285, 332, 327, 338)),
        ("caption", "MATCHED CAMPAIGN", 7, (49, 341, 563, 365)),
        ("table", "| 5 s | 62 |", 7, (108, 376, 503, 469)),
    )
    objects = _by_label(build_structure("src", tables))
    assert [objects[f"Table {n}"].span_id for n in ("VI", "VII", "VIII")] == [
        "src:00002", "src:00005", "src:00008",
    ]  # fmt: skip

    # A sub-figure with no caption of its own (DPA p7) takes no caption from the next
    # page, and leaves the others where they are.
    figures = _placed(
        ("figure", "[Figure description] (a)", 7, (50, 53, 296, 155)),
        ("figure", "[Figure description] (b)", 7, (50, 178, 298, 278)),
        ("caption", "Fig. 6: Latency.", 7, (49, 305, 300, 338)),
        ("figure", "[Figure description] Bars.", 7, (313, 53, 561, 149)),
        ("caption", "Fig. 7: Breakdown.", 7, (312, 160, 563, 181)),
        ("figure", "[Figure description] Six charts.", 8, (50, 55, 562, 255)),
        ("caption", "Fig. 8: Scalability.", 8, (49, 266, 300, 299)),
        ("caption", "Fig. 9: Overlap.", 8, (312, 266, 563, 287)),
    )
    objects = _by_label(build_structure("src", figures))
    assert [objects[f"Fig. {n}"].span_id for n in (6, 7, 8, 9)] == [
        "src:00001", "src:00003", "src:00005", None,
    ]  # fmt: skip
    assert objects["Figure on page 7"].span_id == "src:00000"

    # A caption under one figure and nearer still over the panels of the next (Peeking
    # p7) belongs to the one above, where this paper puts its figure captions.
    between = _placed(
        ("figure", "[Figure description] Two panels.", 6, (48, 253, 301, 330)),
        ("caption", "Fig. 5: Merge threads.", 6, (49, 334, 302, 367)),
        ("figure", "[Figure description] Eight subplots.", 7, (48, 54, 564, 226)),
        ("caption", "Fig. 6: Steady-state updates.", 7, (49, 233, 565, 277)),
        ("figure", "[Figure description] (a)", 7, (48, 280, 167, 362)),
        ("caption", "Fig. 7: Kyber.", 7, (49, 371, 563, 379)),
        ("figure", "[Figure description] (b)", 7, (310, 280, 431, 362)),
    )
    objects = _by_label(build_structure("src", between))
    assert [objects[f"Fig. {n}"].span_id for n in (6, 7)] == ["src:00002", "src:00004"]


def test_a_table_label_printed_as_a_heading_leaves_the_outline() -> None:
    structure = build_structure("src", SPANS)
    assert [h.title for h in structure.outline] == ["Title of the work", "References"]


def test_figure_words_table_titles_and_sentence_ends_leave_the_outline() -> None:
    spans = _spans(
        ("heading", "# I. INTRODUCTION", 1, ["I. INTRODUCTION"]),
        ("heading", "# (a) On-node mode (e.g., a CLI)", 2, ["x"]),
        ("figure", "[Figure description] Two diagrams.", 2, []),
        ("caption", "Fig. 1. Operation modes. (a) on the node.", 2, []),
        ("heading", "# environment.", 2, ["x"]),
        ("heading", "## 3.2 Attention", 3, ["x"]),
        ("heading", "# Scaled Dot-Product Attention", 4, ["x"]),
        ("figure", "[Figure description] A flowchart.", 4, []),
        ("figure", "[Figure description] A schematic.", 4, []),
        ("caption", "Figure 2: (left) Scaled Dot-Product Attention. (right) Multi-Head.", 4, []),
        ("heading", "### 3.2.1 Scaled Dot-Product Attention", 4, ["x"]),
        ("caption", "TABLE V", 7, []),
        ("heading", "# CREDENTIAL SCOPE AND REACHABLE SURFACE.", 7, ["x"]),
        ("table", "| scope | yes |", 7, []),
        ("heading", "# Credential scope and confinement", 7, ["x"]),
        ("heading", "# Attention Visualizations Input-Input Layer5", 13, ["x"]),
        ("figure", "[Figure description] Word alignments.", 13, []),
        ("caption", "Figure 3: An example of the attention mechanism.", 13, []),
        ("heading", "# compute node", 14, ["x"]),
        ("figure", "[Figure description] An architecture.", 14, []),
        ("heading", "# Algorithm 1 GREEDYSEARCH( s, x q , k, L )", 14, ["x"]),
        ("heading", "# System Prompt:", 15, ["x"]),
        ("heading", "# (C2) Quantified interference across media and concurrency.", 15, ["x"]),
        ("heading", "# (RQ1) Does it scale", 15, ["x"]),
        ("paragraph", "You are an expert.", 15, []),
    )  # fmt: skip
    structure = build_structure("src", spans)
    assert [h.title for h in structure.outline] == [
        "I. INTRODUCTION", "3.2 Attention", "3.2.1 Scaled Dot-Product Attention",
        "Credential scope and confinement", "Attention Visualizations Input-Input Layer5",
    ]  # fmt: skip
    table = _by_label(structure)["Table V"]
    assert table.caption == "TABLE V. CREDENTIAL SCOPE AND REACHABLE SURFACE."
    assert table.span_id == "src:00013"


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
