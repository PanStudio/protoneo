"""Parsers: files and text to segments.

PDF, DOCX, PPTX and HTML go through Docling with the pipeline options the
legacy parser builds (``protoneo.knowledge.parser``), so VLM figure
description via ``PictureDescriptionApiOptions`` keeps working inline. The
converted DoclingDocument is segmented item by item so spans keep page and
bbox provenance. Markdown and plain text are segmented directly. LaTeX
sources (a ``.tex`` file, or a ``.zip`` that holds a LaTeX main file) go
through ``protoneo.sources.latex`` and get ``(file, line)`` locators.

``parse`` is a plain top-level function over picklable values so it can run
in a worker process. The import of the legacy parser module is allowed by an
import-linter ``ignore_imports`` entry until S6.04 relocates those helpers.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.errors import ValidationFailed
from protoneo.sources.latex import ZIP_MIME, is_latex_zip, parse_latex, pylatexenc_version
from protoneo.sources.segment import Segment, segment_docling, segment_markdown, segment_text

__all__ = [
    "SEGMENTER_VERSION",
    "IngestOptions",
    "ParseOutput",
    "ParseRequest",
    "SourceFormat",
    "UnsupportedFormat",
    "detect_format",
    "effective_vlm",
    "mime_for",
    "parse",
    "parser_identity",
]

SEGMENTER_VERSION = "1"

SourceFormat = Literal["pdf", "docx", "pptx", "html", "markdown", "text", "latex"]
DOCLING_FORMATS: frozenset[str] = frozenset({"pdf", "docx", "pptx", "html"})

_BY_SUFFIX: dict[str, SourceFormat] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".pptx": "pptx",
    ".html": "html",
    ".htm": "html",
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".tex": "latex",
    ".ltx": "latex",
}
_MIME: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "html": "text/html",
    "markdown": "text/markdown",
    "text": "text/plain",
    "latex": "application/x-tex",
}


class UnsupportedFormat(ValidationFailed):
    type_uri = "urn:protoneo:error:unsupported-format"
    title = "Unsupported source format"


class IngestOptions(BaseModel):
    """How to parse a source. Everything except ``title`` feeds the parse options hash.

    ``fast`` skips VLM figure description. ``vlm`` is the vision endpoint config
    (``url``, ``model``, ``prompt``, ``temperature``, ``top_p``, ``timeout``)
    that the caller builds from settings; without it figures are not described.
    ``docling`` overrides pipeline options (``do_ocr``, ``table_mode``, ...).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    fast: bool = False
    vlm: dict[str, Any] | None = None
    docling: dict[str, Any] | None = None
    title: str | None = None

    def parse_options_hash(self) -> str:
        return sha256_hex(canonical_json(self.model_dump(exclude={"title"})))


@dataclass(frozen=True)
class ParseRequest:
    """One parse job. Exactly one of ``path`` and ``text`` is set."""

    fmt: SourceFormat
    filename: str
    options: IngestOptions = field(default_factory=IngestOptions)
    path: str | None = None
    text: str | None = None


@dataclass(frozen=True)
class ParseOutput:
    segments: list[Segment]
    parser: str
    parser_version: str
    meta: dict[str, Any] = field(default_factory=dict)


def detect_format(
    filename: str, mime: str | None = None, *, path: str | Path | None = None
) -> SourceFormat:
    """The format for a filename, or for a MIME type when the suffix is unknown.

    A ``.zip`` at ``path`` is claimed as LaTeX only when it holds a LaTeX main
    file. Reading it applies the archive guards, so an unsafe archive raises.
    """
    if Path(filename).suffix.lower() == ".zip":
        if path is not None and is_latex_zip(path):
            return "latex"
        raise UnsupportedFormat(f"{filename!r} is not a zip archive of a LaTeX project")
    by_suffix = _BY_SUFFIX.get(Path(filename).suffix.lower())
    if by_suffix is not None:
        return by_suffix
    for fmt, known in _MIME.items():
        if mime and mime.split(";")[0].strip().lower() == known:
            return fmt  # type: ignore[return-value]
    raise UnsupportedFormat(f"unsupported source format: {filename!r} ({mime or 'no mime'})")


def mime_for(fmt: SourceFormat, filename: str | None = None) -> str:
    """The MIME type of the original artifact. A zipped LaTeX project stays a zip."""
    if fmt == "latex" and filename and filename.lower().endswith(".zip"):
        return ZIP_MIME
    return _MIME[fmt]


def _docling_version() -> str:
    try:
        return version("docling")
    except PackageNotFoundError:
        return "unknown"


def parser_identity(fmt: SourceFormat) -> tuple[str, str]:
    """``(parser, parser_version)`` recorded on the source row."""
    if fmt in DOCLING_FORMATS:
        return "docling", f"{_docling_version()}+seg{SEGMENTER_VERSION}"
    if fmt == "latex":
        return "latex", f"pylatexenc{pylatexenc_version()}+seg{SEGMENTER_VERSION}"
    return fmt, SEGMENTER_VERSION


def effective_vlm(options: IngestOptions) -> dict[str, Any] | None:
    """The VLM config Docling receives: none in fast mode or when not enabled."""
    if options.fast or not options.vlm:
        return None
    if not options.vlm.get("url") or not options.vlm.get("enabled", True):
        return None
    return dict(options.vlm)


def _read_text(path: str) -> str:
    from protoneo.knowledge import parser as legacy

    read: Callable[[str], str] = legacy._read_text_with_fallback
    return read(path)


def _convert_docling(path: str, options: IngestOptions) -> tuple[Any, Callable[[Any], str]]:
    """Run Docling with the legacy pipeline options. Returns the document and a figure describer."""
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import DocumentConverter, PdfFormatOption

    from protoneo.knowledge import parser as legacy

    build: Callable[..., Any] = legacy._build_docling_pipeline_options
    describe: Callable[[Any], str] = legacy._collect_picture_annotation
    pipeline = build(effective_vlm(options), dict(options.docling or {}))
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline)}
    )
    result = converter.convert(Path(path))
    return result.document, describe


def _docling_meta(doc: Any, options: IngestOptions) -> dict[str, Any]:
    pages = getattr(doc, "pages", {}) or {}
    sizes = {
        str(no): [round(p.size.width, 2), round(p.size.height, 2)]
        for no, p in sorted(pages.items())
        if getattr(p, "size", None) is not None
    }
    return {
        "page_count": len(pages),
        "page_sizes": sizes,
        "bbox_origin": "top_left",
        "vlm_used": effective_vlm(options) is not None,
    }


def parse(request: ParseRequest) -> ParseOutput:
    """Parse one source into segments. Runs in a worker process; raises on failure."""
    parser, parser_version = parser_identity(request.fmt)
    if request.fmt in DOCLING_FORMATS:
        if request.path is None:
            raise UnsupportedFormat(f"{request.fmt} sources must be ingested from a file")
        doc, describe = _convert_docling(request.path, request.options)
        segments = segment_docling(doc, picture_text=describe)
        meta = _docling_meta(doc, request.options)
        return ParseOutput(segments, parser, parser_version, meta)
    if request.fmt == "latex":
        segments, latex = parse_latex(request.filename, path=request.path, text=request.text)
        return ParseOutput(segments, parser, parser_version, {"latex": latex})
    text = request.text if request.text is not None else _read_text(str(request.path))
    if request.fmt == "markdown":
        segments = segment_markdown(text)
    else:
        segments = segment_text(text)
    return ParseOutput(segments, parser, parser_version, {})
