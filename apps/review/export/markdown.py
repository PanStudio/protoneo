"""Markdown export of an author report.

The stored report body already carries the Decisions table with each
criterion's stance distribution, the sections with their cited quotes, the
metrics and the provenance footer. The export adds a "Cited passages"
appendix that quotes the full text of every span a section cites, looked up
in the run's sources, so a reader can check each anchor without the viewer.
"""

from __future__ import annotations

from apps.review.reports.author_report import AUTHOR_REPORT
from protoneo.sdk import KernelContext, NotFound, Report, RunSpec, Span

__all__ = ["MARKDOWN_MIME", "export_markdown", "load_report", "render_export"]

MARKDOWN_MIME = "text/markdown; charset=utf-8"


async def export_markdown(
    ctx: KernelContext, run_id: str, *, report_id: str | None = None
) -> tuple[str, str, bytes]:
    """``(filename, mime, bytes)`` of the author report of ``run_id`` as Markdown."""
    report, text = await render_export(ctx, run_id, report_id=report_id)
    return f"{_stem(report)}.md", MARKDOWN_MIME, text.encode("utf-8")


async def load_report(ctx: KernelContext, run_id: str, report_id: str | None) -> Report:
    """The given revision, or the latest author report of the run."""
    if report_id is not None:
        report = await ctx.reports.get(report_id)
        if report.run_id != run_id:
            raise NotFound(f"report {report_id!r} does not belong to run {run_id!r}")
        return report
    latest = await ctx.reports.latest(run_id, AUTHOR_REPORT)
    if latest is None:
        raise NotFound(f"run {run_id!r} has no author report")
    return latest


async def render_export(
    ctx: KernelContext, run_id: str, *, report_id: str | None = None
) -> tuple[Report, str]:
    report = await load_report(ctx, run_id, report_id)
    run = await ctx.store.runs.get(run_id)
    if run is None:
        raise NotFound(f"run {run_id!r} not found")
    spans = await _spans(ctx, RunSpec.model_validate(run.spec))
    body = report.body.rstrip() + "\n"
    return report, body + _appendix(report, spans)


async def _spans(ctx: KernelContext, spec: RunSpec) -> dict[str, Span]:
    return {s.span_id: s for sid in spec.sources for s in await ctx.sources.spans(sid)}


def _appendix(report: Report, spans: dict[str, Span]) -> str:
    cited: dict[str, list[str]] = {}
    for section in report.sections:
        for c in section.citations:
            if c.span_id and section.title not in cited.setdefault(c.span_id, []):
                cited[c.span_id].append(section.title)
    if not cited:
        return ""
    lines = ["", "## Cited passages", ""]
    for span_id, titles in cited.items():
        span = spans.get(span_id)
        where = f" ({_where(span)})" if span is not None and _where(span) else ""
        lines += [f"**Span `{span_id}`**{where}, cited in {', '.join(titles)}", ""]
        if span is None:
            lines += ["_The span is not in the run's sources._", ""]
        else:
            lines += [_blockquote(span.text), ""]
    return "\n".join(lines)


def _where(span: Span) -> str:
    loc = span.locator
    parts = [" > ".join(loc.section_path)] if loc.section_path else []
    if loc.page is not None:
        parts.append(f"page {loc.page}")
    if loc.file is not None:
        lines = f":{loc.line_start}" if loc.line_start is not None else ""
        parts.append(f"{loc.file}{lines}")
    return ", ".join(parts)


def _blockquote(text: str) -> str:
    return "\n".join(f"> {line}" if line.strip() else ">" for line in text.strip().splitlines())


def _stem(report: Report) -> str:
    return f"{report.template_id}_{report.run_id}_r{report.revision}"
