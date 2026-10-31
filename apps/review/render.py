"""The plain-text summary ``protoneo review`` prints on stdout when a run stops."""

from __future__ import annotations

from collections.abc import Mapping

from apps.review.orchestrate import ReviewResult

__all__ = ["render_summary"]


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _num(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2f}"


def _secs(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1f}s"


def _usage_rows(title: str, table: Mapping[str, Mapping[str, float]]) -> list[str]:
    lines = [title]
    for key, u in table.items():
        lines.append(
            f"  {key}: {int(u['turns'])} turns, {int(u['prompt_tokens'])} prompt + "
            f"{int(u['completion_tokens'])} completion tokens "
            f"({int(u['reasoning_tokens'])} reasoning), {u['wall_seconds']:.1f}s"
        )
    return lines


def _loads(loads: Mapping[str, list[str]]) -> list[str]:
    lines = ["Model loads per single-resident node (turn order):"]
    for node, seq in loads.items():
        lines.append(f"  {node}: {' -> '.join(seq)} ({len(seq) - 1} change(s))")
    return lines if loads else [*lines, "  none"]


def render_summary(result: ReviewResult, elapsed_seconds: float | None = None) -> str:
    s = result.summary
    lines = [
        f"Run {s.run_id}: {s.status} ({s.stop_reason or 'no stop reason'})",
        f"Title: {s.title}",
        *(f"Report: {path} ({status})" for path, status in result.reports.values()),
        *(() if result.reports else ("Report: not written",)),
        f"Metrics: {result.metrics_path}",
        "",
        "Decisions (kernel, from ledger):",
    ]
    for d in s.decisions:
        label = f" ({d.label})" if d.label else ""
        dist = ", ".join(f"{role}={v}" for role, v in d.distribution.items()) or "none"
        lines.append(f"  {d.criterion_id}: {d.value}{label} by {d.method}; {dist}")
    lines += ["", "Unresolved cruxes (synthesis):"]
    lines += [f"  - {t}" for t in s.unresolved_cruxes] or ["  none"]
    lines += ["Open cruxes at run end (ledger):"]
    lines += [f"  - {t}" for t in s.open_cruxes] or ["  none"]
    by_role = ", ".join(f"{r}={_pct(v)}" for r, v in s.citation_rate_by_role.items())
    lines += [
        "",
        f"Citation verification: {_pct(s.citation_rate)} "
        f"({s.citations['verified']}/{s.citations['total']}); by role: {by_role or 'n/a'}",
        f"Herding index: {_num(s.herding_index)}",
        f"Evidence-backed change ratio: {_pct(s.evidence_backed_change_ratio)}",
        f"Stance changes: {s.stance_changes}; debate steps: {s.debate_steps}",
        "",
        *_usage_rows("Usage by model (all turns, report writing included):", s.usage_by_model),
        *_usage_rows("Usage by role:", s.usage_by_role),
        *_usage_rows("Total:", {"all": s.usage_total}),
        f"Run wall time (start to stop): {_secs(s.wall_seconds)}",
        f"Command wall time (ingest, run, report): {_secs(elapsed_seconds)}",
        "",
        *_loads(s.model_loads),
    ]
    return "\n".join(lines)
