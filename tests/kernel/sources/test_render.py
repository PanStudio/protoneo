"""Source renderings: markers, packs, marker resolution and token estimates."""

from __future__ import annotations

import pytest

from protoneo.core.errors import NotFound
from protoneo.core.spec import Span
from protoneo.sources.render import (
    estimate_tokens,
    render_full,
    render_pack,
    resolve_span_ref,
)


def _span(seq: int, text: str, source: str = "src", kind: str = "para") -> Span:
    return Span(source_id=source, span_id=f"{source}-{seq}", seq=seq, kind=kind, text=text)


DOC = [
    _span(0, "# Title", kind="heading"),
    _span(1, "Intro text."),
    _span(2, "## Method", kind="heading"),
    _span(3, "Method text."),
]


def test_render_full_marks_every_span_in_order() -> None:
    text = render_full(reversed(DOC))
    assert text == "⟦s:0⟧ # Title\n\n⟦s:1⟧ Intro text.\n\n⟦s:2⟧ ## Method\n\n⟦s:3⟧ Method text."


def test_render_full_markers_are_unique_across_sources() -> None:
    text = render_full([*DOC[:2], _span(0, "Other body.", source="other")])
    assert "⟦s1:0⟧ # Title" in text and "⟦s2:0⟧ Other body." in text
    assert "⟦s:" not in text


def test_render_pack_outline_plus_selected_spans() -> None:
    text = render_pack(DOC, ["src-3"])
    outline, passages = text.split("Selected spans:")
    assert "⟦s:0⟧ Title" in outline and "  ⟦s:2⟧ Method" in outline
    assert "Intro text." not in text
    assert passages.strip() == "⟦s:3⟧ Method text."
    with pytest.raises(NotFound):
        render_pack(DOC, ["src-9"])


def test_resolve_span_ref_forms() -> None:
    by_seq = [{s.seq: s for s in DOC}]
    by_id = {s.span_id: s for s in DOC}
    for ref in ("src-3", "s:3", "3", "⟦s:3⟧", "[s:3]", "s3", "s1:3"):
        assert resolve_span_ref(ref, by_seq, by_id) == "src-3", ref
    for ref in ("s:9", "s2:3", "x:3", ""):
        assert resolve_span_ref(ref, by_seq, by_id) is None, ref
    other = {0: _span(0, "x", source="other")}
    assert resolve_span_ref("s:0", [by_seq[0], other], by_id) is None
    assert resolve_span_ref("s2:0", [by_seq[0], other], by_id) == "other-0"


class _Tokenizer:
    def count_tokens(self, text: str) -> int:
        return len(text.split())


def test_estimate_tokens_prefers_the_tokenizer() -> None:
    assert estimate_tokens("one two three", _Tokenizer()) == 3
    assert estimate_tokens("x" * 40) == 10
    assert estimate_tokens("x" * 41, object()) == 11
