"""Figure description at intake (D-29): crops, placeholders, and failures that are never silent."""

from __future__ import annotations

from base64 import b64encode
from pathlib import Path
from typing import Any

from PIL import Image

from protoneo.core.spec import Locator
from protoneo.llm.cache import cache_key
from protoneo.llm.gateway_litellm import ServedModelMismatch, _wire_message
from protoneo.llm.lineup import Lineup
from protoneo.llm.testing import Rule, ScriptedLLM
from protoneo.llm.types import ChatMessage, LLMRequest
from protoneo.llm.vision import image_describer
from protoneo.sources.parsers import IngestOptions, ParseOutput, ParseRequest
from protoneo.sources.segment import Segment, segment_docling
from protoneo.sources.service import SourceService
from protoneo.sources.structure import build_structure
from protoneo.sources.vision import PROMPT_VERSION, vision_options
from protoneo.store import Store

ROUTE = "dyn/vision-model"
VLM = {"route": ROUTE, "prompt_version": PROMPT_VERSION, "inference": {"max_tokens": 64}}
PNG = b"\x89PNG\r\n\x1a\nfake"
PAGE = {"1": [100.0, 100.0]}


def _output(figures: int = 2, *, logo: bool = False, equation: bool = False) -> ParseOutput:
    box = (0.0, 0.0, 50.0, 50.0)
    segments = [_seg("heading", "# Title", None), _seg("paragraph", "Some body text.", None)]
    segments += [
        _seg("figure", "[Figure not described]", box, PNG + bytes([i])) for i in range(figures)
    ]
    if logo:
        segments.append(_seg("figure", "[Figure not described]", (0.0, 0.0, 5.0, 5.0), PNG))
    if equation:
        segments.append(_seg("equation", "[Equation not decoded]", box, PNG + b"eq"))
    return ParseOutput(segments, "docling", "test", {"page_sizes": PAGE})


def _seg(kind: str, text: str, box: Any, crop: bytes | None = None) -> Segment:
    return Segment(kind=kind, text=text, locator=Locator(page=1, bbox=box), crop=crop)


async def _ingest(
    store: Store, tmp_path: Path, output: ParseOutput, llm: ScriptedLLM,
    options: IngestOptions | None = None,
) -> tuple[SourceService, Any]:  # fmt: skip
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF fake")

    def parse(_: ParseRequest) -> ParseOutput:
        return output

    service = SourceService(store, parse_fn=parse, describe=image_describer(llm))
    return service, await service.ingest_file(pdf, options or IngestOptions(vlm=VLM))


async def test_a_picture_gets_its_description_and_a_stored_crop(
    store: Store, tmp_path: Path
) -> None:
    llm = ScriptedLLM([Rule(tags={"kind": "source_figure"}, content="A bar chart.")])
    service, row = await _ingest(store, tmp_path, _output(), llm)
    assert row.status == "ready", row.error
    spans = await service.spans(row.source_id)
    figures = [s for s in spans if s.kind == "figure"]
    assert [s.text for s in figures] == ["[Figure description] A bar chart."] * 2
    assert set(row.meta["crops"]) == {s.span_id for s in figures}
    assert await store.artifacts.get(row.meta["crops"][figures[0].span_id]) == PNG + bytes([0])
    assert row.meta["vision"]["described"] == 2 and row.meta["undescribed"] == 0
    assert "progress" not in row.meta
    assert all(c.messages[0].images[0].startswith("data:image/png;base64,") for c in llm.calls)
    objects = build_structure(row.source_id, spans, row.meta["crops"]).objects
    assert all(o.has_crop and o.status == "described" for o in objects)


async def test_a_logo_keeps_the_placeholder_without_a_call(store: Store, tmp_path: Path) -> None:
    llm = ScriptedLLM(default=lambda _: "A chart.")
    service, row = await _ingest(store, tmp_path, _output(1, logo=True), llm)
    assert llm.count(kind="source_figure") == 1 and row.meta["vision"]["skipped"] == 1
    spans = await service.spans(row.source_id)
    assert sum(s.text == "[Figure not described]" for s in spans) == 1


async def test_equations_decode_or_stay_placeholders(store: Store, tmp_path: Path) -> None:
    llm = ScriptedLLM(
        [
            Rule(tags={"kind": "source_figure"}, content="A chart."),
            Rule(tags={"kind": "source_equation"}, content="$$x = y (4)$$", times=1),
            Rule(tags={"kind": "source_equation"}, content="UNREADABLE"),
        ]
    )
    service, row = await _ingest(store, tmp_path, _output(1, equation=True), llm)
    equation = next(s for s in await service.spans(row.source_id) if s.kind == "equation")
    assert equation.text == "[Equation] x = y (4)"
    objects = build_structure(row.source_id, await service.spans(row.source_id)).objects
    assert next(o for o in objects if o.kind == "equation").label == "Eq. (4)"


async def test_all_crops_failing_fails_the_source_by_name_and_clears_progress(
    store: Store, tmp_path: Path
) -> None:
    mismatch = ServedModelMismatch("served another model")
    llm = ScriptedLLM([Rule(error=mismatch)])
    _, row = await _ingest(store, tmp_path, _output(), llm)
    assert row.status == "failed"
    assert (row.error or "").startswith("FigureDescriptionFailed: all 2 crops failed")
    assert "ServedModelMismatch" in (row.error or "") and row.meta == {}
    assert llm.count(kind="source_figure") == 4  # each crop retries once


async def test_some_crops_failing_leaves_placeholders_and_a_count(
    store: Store, tmp_path: Path
) -> None:
    first_crop_url = "data:image/png;base64," + b64encode(PNG + bytes([0])).decode()

    def fails_first_crop(req: LLMRequest) -> bool:
        return req.messages[0].images[0] == first_crop_url

    llm = ScriptedLLM(
        [Rule(when=fails_first_crop, error=RuntimeError("boom")), Rule(content="A chart.")]
    )
    service, row = await _ingest(store, tmp_path, _output(), llm)
    assert row.status == "ready" and row.meta["undescribed"] == 1
    assert row.meta["vision"]["described"] == 1 and "boom" in row.meta["vision"]["errors"][0]
    texts = [s.text for s in await service.spans(row.source_id) if s.kind == "figure"]
    assert texts == ["[Figure not described]", "[Figure description] A chart."]


async def test_a_crop_cut_off_by_its_token_budget_retries_with_twice_the_budget(
    store: Store, tmp_path: Path
) -> None:
    llm = ScriptedLLM(
        [
            Rule(when=lambda r: r.inference.max_tokens == 64, content="Twelve pan",
                 finish_reason="length"),
            Rule(when=lambda r: r.inference.max_tokens == 128, content="Twelve panels."),
        ]
    )  # fmt: skip
    service, row = await _ingest(store, tmp_path, _output(1), llm)
    assert row.status == "ready" and row.meta["undescribed"] == 0
    texts = [s.text for s in await service.spans(row.source_id) if s.kind == "figure"]
    assert texts == ["[Figure description] Twelve panels."]


async def test_fast_mode_skips_description_but_keeps_spans_and_crops(
    store: Store, tmp_path: Path
) -> None:
    llm = ScriptedLLM()
    options = IngestOptions(fast=True, vlm=VLM)
    service, row = await _ingest(store, tmp_path, _output(), llm, options)
    assert row.status == "ready" and not llm.calls and "vision" not in row.meta
    assert len(row.meta["crops"]) == 2
    assert "[Figure not described]" in (await service.markdown(row.source_id))


def test_a_picture_always_yields_a_span_and_a_crop() -> None:
    class Item:
        label = "picture"
        prov: list[Any] = []

        def get_image(self, _doc: Any) -> Any:
            return Image.new("RGB", (4, 4))

    class Doc:
        def iterate_items(self) -> Any:
            yield Item(), 0

    [segment] = segment_docling(Doc())
    assert segment.kind == "figure" and segment.text == "[Figure not described]"
    assert (segment.crop or b"").startswith(b"\x89PNG")


LINEUP = {
    "name": "t",
    "nodes": {"n": {"resident_models": 1}},
    "models": {"m": {"route": ROUTE, "node": "n", "family": "f", "context_window": 1000}},
}


def test_vision_options_read_the_role() -> None:
    with_role = Lineup.model_validate({**LINEUP, "roles": {"vision": "m"}})
    without = Lineup.model_validate({**LINEUP, "roles": {"other": "m"}})
    local = ScriptedLLM()
    options = vision_options(with_role, local)
    assert options is not None and options["route"] == ROUTE
    assert options["prompt_version"] == PROMPT_VERSION and options["inference"]["temperature"] == 0
    assert vision_options(None, local) is None
    assert vision_options(without, local) is None


def test_requests_without_images_serialize_as_before() -> None:
    plain = ChatMessage(role="user", content="hello")
    assert _wire_message(plain) == {"role": "user", "content": "hello"}
    assert "images" not in plain.model_dump()
    request = LLMRequest(model="m", messages=[plain])
    # Pinned: a request with no images keeps its cache key across this change.
    assert cache_key(request) == (
        "35b545680df565acdfc1cfae4e4544b04cdcbda747bc49618cd997371e923c20"
    )


def test_images_reach_the_wire_and_the_cache_key() -> None:
    message = ChatMessage(role="user", content="hello", images=["data:image/png;base64,AA"])
    assert _wire_message(message)["content"] == [
        {"type": "text", "text": "hello"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}},
    ]
    other = message.model_copy(update={"images": ["data:image/png;base64,BB"]})
    keys = {cache_key(LLMRequest(model="m", messages=[m])) for m in (message, other)}
    assert len(keys) == 2
