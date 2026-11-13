"""Deliberation metrics: does the panel add value, and does it herd (architecture §10.3)?

Every metric is a pure function over a finished ledger, the run's turns and
its spec. ``compute_metrics`` bundles them into one JSON-serializable
``RunMetrics``. ``render_metrics_markdown`` turns that into a compact summary
section for reports. Metrics key participants by ID; only the Markdown shows
roles from the spec.

Normalized values come from ``Scale.normalize``, so herding and dispersion
apply to ordered scales only (numeric, ordinal, boolean). Stances whose value
is off-scale are ignored there, since validation (§8.6) never commits them.
"""

# TODO(S2.04): serve GET /api/v1/runs/{id}/metrics once S1.15 lands; S2.10 wires the route.

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from statistics import fmean
from typing import Any

from pydantic import BaseModel, ConfigDict

from protoneo.core.scale import ScaleValue
from protoneo.core.spec import Criterion, RunSpec, Usage
from protoneo.ledger.cruxes import DEFAULT_CRUX_THRESHOLD, Crux
from protoneo.ledger.reducer import apply, reduce
from protoneo.ledger.state import LedgerState, StanceChange
from protoneo.store import TurnRow

__all__ = [
    "OTHER_FAMILY",
    "CitationStats",
    "Dispersion",
    "HerdingStats",
    "ModelDiversity",
    "RunMetrics",
    "TurnStat",
    "UsageBreakdown",
    "citation_verification",
    "compute_metrics",
    "deliberation_only",
    "dispersion",
    "evidence_backed_change_ratio",
    "herding",
    "model_diversity",
    "render_metrics_markdown",
    "stance_trajectories",
    "unverified_claim_counts",
    "usage",
]

OTHER_FAMILY = "other"
_EPS = 1e-9
_USAGE_INTS = ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens")


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TurnStat(_Model):
    """The slice of a turn that metrics read. ``usage`` holds token counts and ``cost_usd``."""

    turn_id: str
    participant_id: str
    kind: str
    phase: str
    status: str
    model_requested: str | None = None
    model_served: str | None = None
    usage: dict[str, float] = {}
    latency_ms: int | None = None

    @classmethod
    def from_row(cls, row: TurnRow) -> TurnStat:
        raw = row.usage or {}
        clean = {
            k: float(raw[k])
            for k in (*_USAGE_INTS, "cost_usd")
            if isinstance(raw.get(k), (int, float)) and not isinstance(raw.get(k), bool)
        }
        return cls(
            turn_id=row.turn_id, participant_id=row.participant_id, kind=row.kind,
            phase=row.phase, status=row.status, model_requested=row.model_requested,
            model_served=row.model_served, usage=clean, latency_ms=row.latency_ms,
        )  # fmt: skip


class HerdingStats(_Model):
    """Scored stance changes. ``index`` is the mean score, or ``None`` with no changes."""

    index: float | None = None
    toward: int = 0
    away: int = 0
    neutral: int = 0


class Dispersion(_Model):
    """Normalized spread (max - min) of first stances and of current stances."""

    initial: float | None = None
    final: float | None = None


class CitationStats(_Model):
    verified: int = 0
    total: int = 0
    rate: float | None = None


class ModelDiversity(_Model):
    """Model family per AI participant and the Herfindahl index over those families."""

    families: list[str] = []
    by_participant: dict[str, str] = {}
    herfindahl: float | None = None


class UsageBreakdown(_Model):
    total: Usage = Usage()
    by_participant: dict[str, Usage] = {}
    by_phase: dict[str, Usage] = {}
    by_model: dict[str, Usage] = {}


class RunMetrics(_Model):
    stance_trajectories: dict[str, dict[str, list[tuple[int, ScaleValue | None]]]]
    changes: dict[str, int]
    total_changes: int
    evidence_backed_change_ratio: float | None
    herding_index: float | None
    herding: HerdingStats
    herding_by_criterion: dict[str, HerdingStats]
    dispersion: dict[str, Dispersion]
    citation_verification_rate: float | None
    citations: CitationStats
    citations_by_participant: dict[str, CitationStats]
    uncited_claim_count: int
    unverified_claim_count: int
    open_cruxes: list[Crux]
    model_diversity: ModelDiversity
    usage: UsageBreakdown


# Stances


def stance_trajectories(
    state: LedgerState,
) -> dict[str, dict[str, list[tuple[int, ScaleValue | None]]]]:
    """Per criterion and participant, every stance as ``(seq, value)``, oldest first."""
    out: dict[str, dict[str, list[tuple[int, ScaleValue | None]]]] = {}
    for ev in state.events:
        if ev.kind == "stance" and ev.criterion_id is not None:
            out.setdefault(ev.criterion_id, {}).setdefault(ev.speaker, []).append(
                (ev.seq, ev.value)
            )
    return out


def _states_before(state: LedgerState, seqs: Iterable[int]) -> dict[int, LedgerState]:
    """The ledger prefix up to ``seq - 1`` for each requested ``seq``, in one pass."""
    wanted = set(seqs)
    out: dict[int, LedgerState] = {}
    prefix = LedgerState(adjudicators=state.adjudicators)
    for ev in state.events:
        if ev.seq in wanted:
            out[ev.seq] = prefix
        prefix = apply(prefix, ev)
    return out


def _is_evidence_backed(change: StanceChange, before: LedgerState) -> bool:
    return any(
        t in before and before.event(t).kind != "stance" and before.is_trusted(t)
        for t in change.current.targets
    )


def evidence_backed_change_ratio(
    changes: Sequence[StanceChange], befores: Mapping[int, LedgerState]
) -> float | None:
    """Share of changes targeting a non-stance event trusted as of the change (D-07)."""
    if not changes:
        return None
    backed = sum(_is_evidence_backed(c, befores[c.current.seq]) for c in changes)
    return backed / len(changes)


def _herding_score(change: StanceChange, before: LedgerState, criterion: Criterion) -> int:
    """+1 toward the others' mean, -1 away, 0 when level or no one else holds a stance."""
    scale = criterion.scale
    others = [
        scale.normalize(ev.value)
        for pid, ev in before.current_stances(criterion.criterion_id).items()
        if pid != change.current.speaker and ev.value is not None and scale.contains(ev.value)
    ]
    if not others:
        return 0
    mean = fmean(others)
    prev = abs(scale.normalize(_value(change.previous.value)) - mean)
    new = abs(scale.normalize(_value(change.current.value)) - mean)
    if abs(new - prev) <= _EPS:
        return 0
    return 1 if new < prev else -1


def _value(value: ScaleValue | None) -> ScaleValue:
    assert value is not None
    return value


def _scorable(change: StanceChange, criteria: Mapping[str, Criterion]) -> Criterion | None:
    crit = criteria.get(change.current.criterion_id or "")
    if crit is None or not crit.scale.ordered:
        return None
    pair = (change.previous.value, change.current.value)
    return crit if all(v is not None and crit.scale.contains(v) for v in pair) else None


def herding(
    changes: Sequence[StanceChange],
    befores: Mapping[int, LedgerState],
    criteria: Sequence[Criterion],
) -> tuple[HerdingStats, dict[str, HerdingStats]]:
    """Herding overall and per ordered criterion. Near +1 means the panel conforms."""
    by_id = {c.criterion_id: c for c in criteria}
    scores: dict[str, list[int]] = {}
    for change in changes:
        crit = _scorable(change, by_id)
        if crit is not None:
            score = _herding_score(change, befores[change.current.seq], crit)
            scores.setdefault(crit.criterion_id, []).append(score)
    per = {cid: _herding_stats(s) for cid, s in scores.items()}
    return _herding_stats([s for ss in scores.values() for s in ss]), per


def _herding_stats(scores: Sequence[int]) -> HerdingStats:
    return HerdingStats(
        index=fmean(scores) if scores else None,
        toward=scores.count(1), away=scores.count(-1), neutral=scores.count(0),
    )  # fmt: skip


def _spread(values: Iterable[float]) -> float | None:
    vs = list(values)
    return max(vs) - min(vs) if len(vs) >= 2 else None


def dispersion(state: LedgerState, criteria: Sequence[Criterion]) -> dict[str, Dispersion]:
    """Per ordered criterion: spread of each participant's first stance versus current stance."""
    out: dict[str, Dispersion] = {}
    for crit in criteria:
        scale = crit.scale
        if not scale.ordered:
            continue
        first: dict[str, float] = {}
        for ev in state.events:
            if ev.kind == "stance" and ev.criterion_id == crit.criterion_id:
                if ev.speaker not in first and ev.value is not None and scale.contains(ev.value):
                    first[ev.speaker] = scale.normalize(ev.value)
        final = [
            scale.normalize(ev.value)
            for ev in state.current_stances(crit.criterion_id).values()
            if ev.value is not None and scale.contains(ev.value)
        ]
        out[crit.criterion_id] = Dispersion(initial=_spread(first.values()), final=_spread(final))
    return out


# Evidence


def citation_verification(state: LedgerState) -> tuple[CitationStats, dict[str, CitationStats]]:
    """Verified span citations over all span citations, overall and per speaker.

    Citations of ledger events are skipped: they verify by existence, not by quote.
    """
    counts: dict[str, list[int]] = {}
    for ev in state.events:
        for cite in ev.citations:
            if cite.span_id is not None:
                c = counts.setdefault(ev.speaker, [0, 0])
                c[0] += cite.status == "verified"
                c[1] += 1
    per = {pid: _citation_stats(v, t) for pid, (v, t) in sorted(counts.items())}
    verified = sum(c[0] for c in counts.values())
    total = sum(c[1] for c in counts.values())
    return _citation_stats(verified, total), per


def _citation_stats(verified: int, total: int) -> CitationStats:
    return CitationStats(verified=verified, total=total, rate=verified / total if total else None)


def unverified_claim_counts(state: LedgerState) -> tuple[int, int]:
    """Claims with verification ``uncited`` and claims with verification ``unverified``."""
    tally = Counter(ev.verification for ev in state.events if ev.kind == "claim")
    return tally["uncited"], tally["unverified"]


# Models and usage


def model_diversity(spec: RunSpec, families: Mapping[str, str]) -> ModelDiversity:
    """Herfindahl index of model families across AI participants: 1.0 means one family."""
    by_pid = {
        p.participant_id: families.get(p.model, OTHER_FAMILY)
        for p in spec.participants
        if p.kind == "ai" and p.model
    }
    if not by_pid:
        return ModelDiversity()
    shares = Counter(by_pid.values())
    hhi = sum((n / len(by_pid)) ** 2 for n in shares.values())
    return ModelDiversity(families=sorted(shares), by_participant=by_pid, herfindahl=hhi)


def _turn_usage(turn: TurnStat) -> Usage:
    u = turn.usage
    return Usage(
        **{k: int(u.get(k, 0)) for k in _USAGE_INTS},
        cost_usd=u.get("cost_usd", 0.0),
        wall_seconds=(turn.latency_ms or 0) / 1000,
        turns=1,
    )


def usage(turns: Sequence[TurnStat]) -> UsageBreakdown:
    """Tokens, cost, summed latency and turn counts per participant, phase, served model."""
    total = Usage()
    groups: tuple[dict[str, Usage], ...] = ({}, {}, {})
    for turn in turns:
        u = _turn_usage(turn)
        total = total.plus(u)
        keys = (turn.participant_id, turn.phase, turn.model_served or "unknown")
        for group, key in zip(groups, keys, strict=True):
            group[key] = group.get(key, Usage()).plus(u)
    by_participant, by_phase, by_model = (dict(sorted(g.items())) for g in groups)
    return UsageBreakdown(
        total=total, by_participant=by_participant, by_phase=by_phase, by_model=by_model
    )


# Entry point


OUT_OF_PROTOCOL_PHASES = frozenset({"report", "probe", "judge"})
"""Report writing, interviews and audits of a written report happen after or beside the
deliberation; metrics ignore them."""


def deliberation_only(
    state: LedgerState, turns: Iterable[TurnRow]
) -> tuple[LedgerState, list[TurnStat]]:
    """The ledger and turn stats without report and probe turns or the events they wrote."""
    kept = [t for t in turns if t.phase not in OUT_OF_PROTOCOL_PHASES]
    dropped = {t.turn_id for t in turns if t.phase in OUT_OF_PROTOCOL_PHASES}
    events = [
        ev for ev in state.events if ev.turn_id not in dropped and "probe" not in ev.ext
    ]
    if len(events) != len(state.events):
        state = reduce(events, adjudicators=state.adjudicators)
    return state, [TurnStat.from_row(t) for t in kept]


def compute_metrics(
    state: LedgerState,
    turns: Sequence[TurnStat],
    spec: RunSpec,
    *,
    families: Mapping[str, str] | None = None,
    crux_threshold: float = DEFAULT_CRUX_THRESHOLD,
) -> RunMetrics:
    """Every §10.3 metric for a finished run. ``families`` maps model names to families."""
    changes = list(state.stance_changes())
    befores = _states_before(state, (c.current.seq for c in changes))
    herd, herd_per = herding(changes, befores, spec.criteria)
    cites, cites_per = citation_verification(state)
    uncited, unverified = unverified_claim_counts(state)
    per_criterion = Counter(c.current.criterion_id or "" for c in changes)
    return RunMetrics(
        stance_trajectories=stance_trajectories(state),
        changes=dict(sorted(per_criterion.items())),
        total_changes=len(changes),
        evidence_backed_change_ratio=evidence_backed_change_ratio(changes, befores),
        herding_index=herd.index, herding=herd, herding_by_criterion=herd_per,
        dispersion=dispersion(state, spec.criteria),
        citation_verification_rate=cites.rate, citations=cites,
        citations_by_participant=cites_per,
        uncited_claim_count=uncited, unverified_claim_count=unverified,
        open_cruxes=state.cruxes(spec.criteria, crux_threshold),
        model_diversity=model_diversity(spec, families or {}),
        usage=usage(turns),
    )  # fmt: skip


# Markdown


def _fmt(x: float | None, digits: int = 2) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _table(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines


def _labels(spec: RunSpec) -> dict[str, str]:
    """Participant roles for display, with the ID appended when two share a role."""
    roles = Counter(p.role for p in spec.participants)
    return {
        p.participant_id: p.role if roles[p.role] == 1 else f"{p.role} ({p.participant_id})"
        for p in spec.participants
    }


def _usage_lines(m: RunMetrics, name: Mapping[str, str]) -> list[str]:
    def row(label: str, u: Usage) -> list[Any]:
        return [label, u.turns, u.prompt_tokens, u.completion_tokens, u.reasoning_tokens,
                u.total_tokens, f"{u.cost_usd:.4f}", f"{u.wall_seconds:.1f}"]  # fmt: skip

    header = ["Participant", "Turns", "Prompt", "Completion", "Reasoning", "Total",
              "Cost (USD)", "Wall (s)"]  # fmt: skip
    rows = [row(name.get(p, p), u) for p, u in m.usage.by_participant.items()]
    return _table(header, [*rows, row("**All**", m.usage.total)])


def _criterion_lines(m: RunMetrics, spec: RunSpec) -> list[str]:
    ids = [c.criterion_id for c in spec.criteria]
    ids += sorted(set(m.changes) - set(ids))
    rows = []
    for cid in ids:
        herd = m.herding_by_criterion.get(cid, HerdingStats())
        disp = m.dispersion.get(cid)
        rows.append([
            cid, m.changes.get(cid, 0), _fmt(herd.index),
            _fmt(disp.initial) if disp else "n/a", _fmt(disp.final) if disp else "n/a",
        ])  # fmt: skip
    header = ["Criterion", "Stance changes", "Herding", "Spread initial", "Spread final"]
    return _table(header, rows)


def _citation_lines(m: RunMetrics, name: Mapping[str, str]) -> list[str]:
    rows = [[name.get(p, p), s.verified, s.total, _pct(s.rate)]
            for p, s in m.citations_by_participant.items()]  # fmt: skip
    c = m.citations
    rows.append(["**All**", c.verified, c.total, _pct(c.rate)])
    return _table(["Participant", "Verified", "Citations", "Rate"], rows)


def render_metrics_markdown(metrics: RunMetrics, spec: RunSpec) -> str:
    """A compact Markdown section summarizing ``metrics`` for a human reader."""
    m, name = metrics, _labels(spec)
    div = m.model_diversity
    claim_cruxes = sum(c.kind == "claim" for c in m.open_cruxes)
    lines = [
        "## Deliberation metrics", "",
        f"- Stance changes: {m.total_changes}",
        f"- Herding index: {_fmt(m.herding_index)} "
        f"(toward {m.herding.toward}, away {m.herding.away}, neutral {m.herding.neutral})",
        f"- Evidence-backed change ratio: {_pct(m.evidence_backed_change_ratio)}",
        f"- Citation verification rate: {_pct(m.citation_verification_rate)}",
        f"- Uncited claims: {m.uncited_claim_count}; "
        f"unverified claims: {m.unverified_claim_count}",
        f"- Open cruxes: {len(m.open_cruxes)} "
        f"({len(m.open_cruxes) - claim_cruxes} criterion, {claim_cruxes} claim)",
        f"- Model diversity: {', '.join(div.families) or 'none'} "
        f"(Herfindahl {_fmt(div.herfindahl)})",
        "", "### Usage", "", *_usage_lines(m, name),
        "", "### Stances", "", *_criterion_lines(m, spec),
        "", "### Citations", "", *_citation_lines(m, name),
    ]  # fmt: skip
    return "\n".join(lines) + "\n"
