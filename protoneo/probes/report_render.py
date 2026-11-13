"""Markdown rendering of a report revision (§10.2, rule 6, rule 7).

The Decisions table reads ``Report.structured`` only, so a number in the table
always matches the record or a protected human edit. Section prose follows,
then each section's verified citations, then its unverified ones listed openly
rather than dropped.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from protoneo.core.errors import NotFound
from protoneo.core.spec import Citation, RunSpec
from protoneo.probes.metrics import RunMetrics, render_metrics_markdown
from protoneo.probes.report_bindings import get_path, role_labels
from protoneo.probes.report_types import FieldBinding, Report, ReportSection, ReportTemplate

__all__ = ["ADVISORY_NOTE", "render_report_markdown"]

ADVISORY_NOTE = (
    "Machine-generated and advisory. Decisions and numbers are copied from the deliberation "
    "record; the prose is model-written and a person makes the final call."
)


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _is_edited(field: str, protected: Sequence[str]) -> bool:
    return any(p == field or p.startswith(field + ".") for p in protected)


def _lookup(structured: Mapping[str, Any], field: str) -> Any:
    try:
        return get_path(structured, field)
    except KeyError:
        return None


def _label(criterion_id: str, value: Any, spec: RunSpec) -> str | None:
    try:
        return spec.criterion(criterion_id).scale.label_for(value)
    except (NotFound, ValueError):
        return None


def _decision_text(item: Mapping[str, Any], spec: RunSpec) -> str:
    value = item.get("value")
    if value is None:
        return "no decision" if item.get("status") == "no_decision" else "unresolved"
    label = _label(str(item.get("criterion_id")), value, spec)
    if isinstance(value, bool) and label:
        return label
    return f"{value} ({label})" if label and label != str(value) else str(value)


def _stance_text(criterion_id: str, value: Any, spec: RunSpec) -> str:
    """A seat's value as the form words it when it is yes/no; graded values stay numbers."""
    if isinstance(value, bool):
        return _label(criterion_id, value, spec) or str(value)
    return str(value)


def _decision_row(
    b: FieldBinding, report: Report, template: ReportTemplate, spec: RunSpec
) -> list[str]:
    item = _lookup(report.structured, b.field)
    item = item if isinstance(item, Mapping) else {"value": item, "criterion_id": b.ref}
    try:
        title = spec.criterion(b.ref).title
    except NotFound:
        title = b.ref
    decided = _decision_text(item, spec)
    dist_binding = template.binding_for("distribution", b.ref)
    dist_text = "n/a"
    if dist_binding is not None:
        dist = _lookup(report.structured, dist_binding.field)
        labels = role_labels(spec)
        if isinstance(dist, Mapping):
            dist_text = ", ".join(
                f"{labels.get(p, p)}: {_stance_text(b.ref, v, spec)}" for p, v in dist.items()
            )
            dist_text = dist_text or "none"
        if _is_edited(dist_binding.field, report.protected_fields):
            dist_text += " (edited)"
    if _is_edited(b.field, report.protected_fields):
        decided += " (edited by a person)"
    return [title, decided, str(item.get("method") or "n/a"), dist_text]


def _decisions(report: Report, template: ReportTemplate, spec: RunSpec) -> list[str]:
    rows = [
        _decision_row(b, report, template, spec)
        for b in template.bindings
        if b.source == "decision"
    ]
    if not rows:
        return []
    lines = ["## Decisions", "", "| Criterion | Decision | Method | Stances |", "|---|---|---|---|"]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return [*lines, ""]


def _ref(c: Citation) -> str:
    return f"span `{c.span_id}`" if c.span_id else f"event `{c.event_id}`"


def _quote(c: Citation) -> str:
    text = " ".join(c.quote.split())
    return f': "{text}"' if text else ""


def _section(s: ReportSection) -> list[str]:
    lines = [f"## {s.title}", ""]
    if s.body_md.strip():
        lines += [s.body_md.strip(), ""]
    verified = [c for c in s.citations if c.status == "verified"]
    unverified = [c for c in s.citations if c.status != "verified"]
    if verified:
        lines += ["**Evidence**", ""]
        lines += [f"{i}. {_ref(c)}{_quote(c)}" for i, c in enumerate(verified, start=1)]
        lines.append("")
    if unverified:
        lines += ["**Unverified citations** (the quote was not found where it was cited)", ""]
        lines += [f"- {_ref(c)}{_quote(c)} ({c.status})" for c in unverified]
        lines.append("")
    return lines


def _provenance(report: Report, template: ReportTemplate, spec: RunSpec) -> list[str]:
    panel = "; ".join(f"{p.role} ({p.model or p.kind})" for p in spec.participants)
    w = template.writer
    lines = [
        "## Provenance", "",
        f"- Run: `{report.run_id}`",
        f"- Spec hash: `{spec.spec_hash()}`",
        f"- Report: `{report.template_id}` ({report.status})",
        f"- Panel: {panel}",
        f"- Writer: {w.role} ({w.model})",
        f"- Date: {report.created_at or 'n/a'}",
    ]  # fmt: skip
    if report.edited_by:
        lines.append(f"- Edited by: {report.edited_by}")
    notes = spec.meta.get("provenance_notes")
    if isinstance(notes, list):
        lines += [f"- {note}" for note in notes if isinstance(note, str) and note.strip()]
    return [*lines, "", ADVISORY_NOTE]


def render_report_markdown(
    report: Report, template: ReportTemplate, spec: RunSpec, metrics: RunMetrics
) -> str:
    """The full Markdown body of ``report``."""
    lines = [f"# {template.title}", ""]
    lines += _decisions(report, template, spec)
    for s in report.sections:
        lines += _section(s)
    lines += [render_metrics_markdown(metrics, spec).rstrip(), ""]
    lines += _provenance(report, template, spec)
    return "\n".join(lines) + "\n"
