"""PDF export of an author report: the Markdown export typeset with WeasyPrint."""

from __future__ import annotations

import asyncio

import markdown
from weasyprint import HTML

from apps.review.export.markdown import render_export
from protoneo.sdk import KernelContext

__all__ = ["PDF_MIME", "export_pdf", "markdown_to_pdf"]

PDF_MIME = "application/pdf"

_CSS = """\
@page { size: A4; margin: 2cm; @bottom-right { content: counter(page); font-size: 9pt; } }
body { font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-size: 10.5pt;
       line-height: 1.5; color: #222; }
h1 { font-size: 18pt; border-bottom: 2px solid #000; padding-bottom: 6px; }
h2 { font-size: 13.5pt; border-bottom: 1px solid #ccc; padding-bottom: 4px; margin-top: 22px; }
code { font-family: monospace; font-size: 9pt; background: #f4f4f4; padding: 1px 3px; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 14px; font-size: 9.5pt; }
th, td { border: 1px solid #ccc; padding: 4px 6px; text-align: left; vertical-align: top; }
th { background: #f0f0f0; }
blockquote { margin: 4px 0 12px; padding: 4px 10px; border-left: 3px solid #999;
             color: #333; background: #fafafa; }
ul, ol { padding-left: 20px; }
li { margin-bottom: 3px; }
"""


async def export_pdf(
    ctx: KernelContext, run_id: str, *, report_id: str | None = None
) -> tuple[str, str, bytes]:
    """``(filename, mime, bytes)`` of the author report of ``run_id`` as PDF."""
    report, text = await render_export(ctx, run_id, report_id=report_id)
    data = await asyncio.to_thread(markdown_to_pdf, text)
    return f"{report.template_id}_{report.run_id}_r{report.revision}.pdf", PDF_MIME, data


def markdown_to_pdf(text: str) -> bytes:
    """Typeset Markdown. Raw HTML in model or source text is shown as text, never parsed."""
    body = markdown.markdown(text.replace("<", "&lt;"), extensions=["tables"])
    page = f"<html><head><meta charset='utf-8'><style>{_CSS}</style></head><body>{body}</body>"
    return bytes(HTML(string=page + "</html>").write_pdf())
