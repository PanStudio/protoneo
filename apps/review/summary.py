"""The end-of-run review summary: decisions, cruxes, evidence quality, cost and model loads.

Every number is read from the record: decisions and their distributions from
the kernel's ``system`` decision events, rates and counts from the metrics,
tokens and wall time from the turn rows. ``model_loads`` replays which model
each single-resident node served, in turn order, so a run can prove it paid
one swap per node (D-24).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from apps.review.reports.author_report import WRITER_ID
from protoneo.sdk import Lineup, RunRecord, TurnRow

__all__ = ["CriterionSummary", "ReviewSummary", "model_loads", "summarize"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CriterionSummary(_Model):
    criterion_id: str
    title: str
    value: Any = None
    label: str | None = None
    method: str
    distribution: dict[str, Any]
    """Role ID to that role's final stance value."""


class ReviewSummary(_Model):
    run_id: str
    status: str
    stop_reason: str | None
    title: str
    decisions: list[CriterionSummary]
    unresolved_cruxes: list[str]
    open_cruxes: list[str]
    citation_rate: float | None
    citations: dict[str, int]
    citation_rate_by_role: dict[str, float | None]
    herding_index: float | None
    evidence_backed_change_ratio: float | None
    stance_changes: int
    debate_steps: int
    usage_by_model: dict[str, dict[str, float]]
    usage_by_role: dict[str, dict[str, float]]
    usage_total: dict[str, float]
    wall_seconds: float | None
    model_loads: dict[str, list[str]]


def _role_of(record: RunRecord) -> dict[str, str]:
    roles = {p.participant_id: p.tags.get("role_id", p.participant_id)
             for p in record.spec.participants}  # fmt: skip
    return roles | {WRITER_ID: "report_writer"}


def _decisions(record: RunRecord, role_of: dict[str, str]) -> list[CriterionSummary]:
    out: list[CriterionSummary] = []
    for cid, ev in record.decisions.items():
        crit = record.spec.criterion(cid)
        dist = ev.ext.get("distribution", {})
        label = crit.scale.label_for(ev.value) if ev.value is not None else None
        out.append(
            CriterionSummary(
                criterion_id=cid, title=crit.title, value=ev.value, label=label,
                method=str(ev.ext.get("method", crit.decision_rule)),
                distribution={role_of.get(pid, pid): v for pid, v in dist.items()},
            )
        )  # fmt: skip
    return out


def _synthesis_cruxes(record: RunRecord) -> list[str]:
    """Unresolved cruxes as the synthesizer stated them, from the latest synthesis note."""
    texts: list[str] = []
    for ev in record.ledger.events:
        if ev.kind == "note" and "synthesis" in ev.tags:
            cruxes = ev.ext.get("synthesis", {}).get("cruxes", [])
            texts = [str(c["text"]) for c in cruxes if c.get("status") == "unresolved"]
    return texts


def _open_cruxes(record: RunRecord, role_of: dict[str, str]) -> list[str]:
    lines: list[str] = []
    for crux in record.metrics.open_cruxes:
        if crux.kind == "criterion":
            values = ", ".join(f"{role_of.get(p, p)}={v}" for p, v in crux.values.items())
            lines.append(f"{crux.criterion_id}: spread {crux.spread:.2f} ({values})")
        elif crux.event_id and crux.event_id in record.ledger:
            ev = record.ledger.event(crux.event_id)
            who = role_of.get(ev.speaker, ev.speaker)
            lines.append(f"{crux.event_id} ({who}): {ev.text} [open: {', '.join(crux.open_items)}]")
    return lines


_TOKENS = ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens")


def _usage(record: RunRecord, key: Callable[[TurnRow], str]) -> dict[str, dict[str, float]]:
    """Tokens and summed model latency per key over every executed turn, writers included."""
    out: dict[str, dict[str, float]] = {}
    for t in record.turns:
        if t.model_served is None and not t.usage:
            continue
        row = out.setdefault(key(t), dict.fromkeys(("turns", *_TOKENS, "wall_seconds"), 0.0))
        row["turns"] += 1
        for k in _TOKENS:
            value = (t.usage or {}).get(k, 0)
            row[k] += value if isinstance(value, (int, float)) else 0
        row["wall_seconds"] = round(row["wall_seconds"] + (t.latency_ms or 0) / 1000, 1)
    return dict(sorted(out.items()))


def _wall(record: RunRecord) -> float | None:
    run = record.run
    if not run.started_at or not run.finished_at:
        return None
    delta = datetime.fromisoformat(run.finished_at) - datetime.fromisoformat(run.started_at)
    return round(delta.total_seconds(), 1)


def model_loads(record: RunRecord, lineup: Lineup | None) -> dict[str, list[str]]:
    """Per single-resident node, the models it served in turn order, repeats collapsed."""
    if lineup is None:
        return {}
    node_of = {m.route: m.node for m in lineup.models.values()}
    single = {n for n, node in lineup.nodes.items() if node.resident_models == 1}
    loads: dict[str, list[str]] = {n: [] for n in sorted(single)}
    turns = sorted(record.turns, key=lambda t: (t.created_at, t.finished_at or "", t.turn_id))
    for t in turns:
        node = node_of.get(t.model_requested or "")
        if node in loads and t.model_served:
            seq = loads[node]
            if not seq or seq[-1] != t.model_requested:
                seq.append(t.model_requested or "")
    return {n: seq for n, seq in loads.items() if seq}


def summarize(record: RunRecord, lineup: Lineup | None) -> ReviewSummary:
    m, role_of = record.metrics, _role_of(record)
    return ReviewSummary(
        run_id=record.run.run_id, status=record.run.status, stop_reason=record.run.stop_reason,
        title=record.spec.title, decisions=_decisions(record, role_of),
        unresolved_cruxes=_synthesis_cruxes(record), open_cruxes=_open_cruxes(record, role_of),
        citation_rate=m.citation_verification_rate,
        citations={"verified": m.citations.verified, "total": m.citations.total},
        citation_rate_by_role={
            role_of.get(p, p): s.rate for p, s in m.citations_by_participant.items()
        },
        herding_index=m.herding_index, evidence_backed_change_ratio=m.evidence_backed_change_ratio,
        stance_changes=m.total_changes,
        debate_steps=len({t.step_index for t in record.turns if t.phase == "debate"}),
        usage_by_model=_usage(record, lambda t: t.model_requested or "unknown"),
        usage_by_role=_usage(record, lambda t: role_of.get(t.participant_id, t.participant_id)),
        usage_total=_usage(record, lambda t: "all").get("all", {}), wall_seconds=_wall(record),
        model_loads=model_loads(record, lineup),
    )  # fmt: skip
