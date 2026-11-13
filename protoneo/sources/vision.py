"""Figure and equation description, after the parse and before spans commit (D-29).

``vision_options`` reads the lineup's ``vision`` role into ``IngestOptions.vlm``, so
the route and prompt version feed the parse options hash. ``describe_crops`` walks
the crops the parser cut and replaces each placeholder through an injected describer
(``protoneo.llm.vision``). A crop gets one retry with twice the token budget. If every
attempted crop fails the source fails with ``FigureDescriptionFailed``; if only some
fail the source is ready with placeholders, and ``meta.vision`` counts them.

``lineup`` and ``llm`` are duck-typed here because this layer may not import the llm
layer.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from protoneo.core.errors import ProtoNeoError
from protoneo.core.spec import InferenceParams
from protoneo.sources.segment import (
    EQUATION_DECODED,
    EQUATION_PLACEHOLDER,
    FIGURE_DESCRIBED,
    FIGURE_PLACEHOLDER,
    Segment,
)

__all__ = [
    "PROMPT_VERSION",
    "Describer",
    "FigureDescriptionFailed",
    "ProgressFn",
    "describe_crops",
    "vision_options",
]

log = logging.getLogger(__name__)

Describer = Callable[[str, InferenceParams, str, bytes, str], Awaitable[tuple[str, dict[str, int]]]]
"""Route, inference, prompt, PNG and tag kind to the answer text and its token usage."""
ProgressFn = Callable[[str, int, int], Awaitable[None]]
"""Stage, done and total."""

PROMPT_VERSION = "1"
VISION_ROLE = "vision"
FIGURE_KIND = "source_figure"
EQUATION_KIND = "source_equation"
UNREADABLE = "UNREADABLE"
FIGURE_PROMPT = (
    "Describe this figure from a document. State the chart or diagram type, the axes or "
    "components, the series, the main trend and the visible numbers. State only what is "
    "visible; do not guess at what the figure is meant to show. Use short plain prose "
    "with no headings."
)
EQUATION_PROMPT = (
    "Transcribe this equation from a document as LaTeX. Answer with the LaTeX only, "
    "without $ delimiters. If the equation carries a printed number, end with that number "
    f"in parentheses. If you cannot read it, answer exactly {UNREADABLE}."
)
_CONCURRENCY = 2
_ATTEMPTS = 2
_MIN_PAGE_FRACTION = 0.01
_MAX_TOKENS = 1024
_MAX_ERRORS = 5
_DELIMITERS = re.compile(r"^(?:```\w*|\$\$?|\\\[)\s*|\s*(?:```|\$\$?|\\\])$")


class FigureDescriptionFailed(ProtoNeoError):
    """Every attempted crop failed. Uploading again retries; ``fast`` skips description."""

    type_uri = "urn:protoneo:error:figure-description-failed"
    title = "Figure description failed"
    status = 502


def vision_options(lineup: Any, llm: Any) -> dict[str, Any] | None:
    """``IngestOptions.vlm`` from the lineup's ``vision`` role, or None with no lineup or no
    such role."""
    if lineup is None or VISION_ROLE not in lineup.roles():
        return None
    binding = lineup.resolve(VISION_ROLE)
    inference = binding.inference.model_copy(
        update={
            "temperature": 0.0 if binding.inference.temperature is None
            else binding.inference.temperature,
            "max_tokens": min(binding.inference.max_tokens, _MAX_TOKENS),
        }
    )  # fmt: skip
    return {
        "route": binding.route,
        "prompt_version": PROMPT_VERSION,
        "inference": inference.model_dump(mode="json"),
    }


def _too_small(segment: Segment, page_sizes: Mapping[str, Sequence[float]]) -> bool:
    """A logo or an icon. A figure of unknown size gets described."""
    box, page = segment.locator.bbox, segment.locator.page
    size = page_sizes.get(str(page))
    if box is None or not size:
        return False
    area = abs(box[2] - box[0]) * abs(box[3] - box[1])
    return area < _MIN_PAGE_FRACTION * size[0] * size[1]


def _clean_latex(text: str) -> str:
    return " ".join(_DELIMITERS.sub("", text.strip()).split())


class _Run:
    """One source's description pass: its describer, counts and first errors."""

    def __init__(self, vlm: Mapping[str, Any], describe: Describer, progress: ProgressFn) -> None:
        self.route = str(vlm["route"])
        self.inference = InferenceParams.model_validate(vlm.get("inference") or {})
        self.describe = describe
        self.progress = progress
        self.semaphore = asyncio.Semaphore(_CONCURRENCY)
        self.usage: Counter[str] = Counter()
        self.failed = 0
        self.errors: list[str] = []

    async def answer(self, prompt: str, png: bytes, kind: str) -> str | None:
        """The model's answer after up to two tries, or None when both failed.

        The retry gets twice the token budget: at temperature 0 the same budget cuts a
        figure with many panels off at the same place again.
        """
        inference = self.inference
        for attempt in range(1, _ATTEMPTS + 1):
            try:
                text, usage = await self.describe(self.route, inference, prompt, png, kind)
            except Exception as exc:  # noqa: BLE001  (a failed crop must not stop the others)
                log.warning("%s attempt %d on %s failed: %s", kind, attempt, self.route, exc)
                if attempt == _ATTEMPTS:
                    self.failed += 1
                    if len(self.errors) < _MAX_ERRORS:
                        self.errors.append(str(exc))
                inference = self.inference.model_copy(
                    update={"max_tokens": 2 * self.inference.max_tokens}
                )
                continue
            self.usage.update(usage)
            return text
        return None

    async def stage(
        self, stage: str, segments: list[Segment], jobs: list[int], prompt: str, kind: str,
        render: Callable[[str], str | None],
    ) -> int:  # fmt: skip
        """Describe ``jobs`` (segment indexes) in place. Returns how many got text."""
        done = described = 0
        if jobs:
            await self.progress(stage, 0, len(jobs))

        async def one(index: int) -> None:
            nonlocal done, described
            png = segments[index].crop
            assert png is not None
            async with self.semaphore:
                answer = await self.answer(prompt, png, kind)
            text = render(answer) if answer is not None else None
            if text is not None:
                segments[index] = replace(segments[index], text=text)
                described += 1
            done += 1
            await self.progress(stage, done, len(jobs))

        await asyncio.gather(*(one(i) for i in jobs))
        return described


def _render_figure(answer: str) -> str:
    return f"{FIGURE_DESCRIBED} {' '.join(answer.split())}"


def _render_equation(answer: str) -> str | None:
    latex = _clean_latex(answer)
    return None if not latex or UNREADABLE in latex else f"{EQUATION_DECODED} {latex}"


def _jobs(
    segments: Sequence[Segment], page_sizes: Mapping[str, Sequence[float]]
) -> tuple[list[int], list[int], int]:
    """Indexes of the figures and equations to describe, and how many figures keep the
    placeholder without a call: too small, or the parser could cut no crop."""
    figures, equations, skipped = [], [], 0
    for index, seg in enumerate(segments):
        if seg.kind == "figure" and seg.text == FIGURE_PLACEHOLDER:
            if seg.crop is None or _too_small(seg, page_sizes):
                skipped += 1
            else:
                figures.append(index)
        elif seg.kind == "equation" and seg.text == EQUATION_PLACEHOLDER and seg.crop is not None:
            equations.append(index)
    return figures, equations, skipped


async def describe_crops(
    segments: Sequence[Segment],
    vlm: Mapping[str, Any],
    describe: Describer | None,
    page_sizes: Mapping[str, Sequence[float]],
    progress: ProgressFn,
) -> tuple[list[Segment], dict[str, Any]]:
    """The segments with their placeholders described, and ``meta.vision``."""
    out = list(segments)
    figures, equations, skipped = _jobs(out, page_sizes)
    attempted = len(figures) + len(equations)
    if describe is None:
        if attempted:
            raise FigureDescriptionFailed(f"no describer for {attempted} crops")
        return out, _summary(str(vlm["route"]), 0, 0, skipped, Counter(), [])
    run = _Run(vlm, describe, progress)
    described = await run.stage(
        "figures", out, figures, FIGURE_PROMPT, FIGURE_KIND, _render_figure
    )
    described += await run.stage(
        "equations", out, equations, EQUATION_PROMPT, EQUATION_KIND, _render_equation
    )
    if attempted and run.failed == attempted:
        cause = run.errors[-1] if run.errors else "unknown"
        raise FigureDescriptionFailed(
            f"all {attempted} crops failed on {run.route}. Upload again to retry, or use fast "
            f"mode to skip description. Last error: {cause}"
        )
    return out, _summary(
        run.route, described, attempted - described, skipped, run.usage, run.errors
    )


def _summary(
    route: str, described: int, undescribed: int, skipped: int, usage: Counter[str],
    errors: list[str],
) -> dict[str, Any]:  # fmt: skip
    return {
        "route": route, "described": described, "undescribed": undescribed, "skipped": skipped,
        "usage": dict(usage), "errors": errors,
    }  # fmt: skip
