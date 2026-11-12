"""A run's record as the reader sees it: one compact line per event.

The digest names speakers and roles plainly (the reader explains what was
said, it does not judge participants blind), keeps each event's own
verification label, and maps the spans an event cites to the source's
markers. Probe turns are not part of the record. When the record does not fit
its budget, events citing the passage asked about come first, then the most
recent; the coverage line says how many were left out, so nothing is cut
silently.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import Any

from protoneo.core.spec import RunSpec, Span
from protoneo.probes.interview import PROBE_PHASE
from protoneo.sources.render import estimate_tokens, span_marker
from protoneo.store import LedgerRow, Store

__all__ = ["Record", "RecordEvent", "RenderedRecord", "load_record", "render_record"]

_TEXT_CAP = 1200
_VALUE_CAP = 120


@dataclass(frozen=True)
class RecordEvent:
    event_id: str
    seq: int
    line: str
    text: str
    span_ids: frozenset[str]


@dataclass(frozen=True)
class Record:
    run_id: str
    title: str
    events: list[RecordEvent]


@dataclass(frozen=True)
class RenderedRecord:
    text: str
    coverage: str
    events: dict[str, str]
    """Event id to full text, for the events shown: what event citations verify against."""


async def load_record(store: Store, run_id: str, spans: Sequence[Span]) -> Record:
    """The run's events outside probe turns, as digest lines."""
    run = await store.runs.get(run_id)
    spec = RunSpec.model_validate(run.spec) if run is not None else None
    roles = {p.participant_id: p.role for p in spec.participants} if spec else {}
    probes = {t.turn_id for t in await store.turns.list_for_run(run_id) if t.phase == PROBE_PHASE}
    markers = {s.span_id: span_marker(s.seq)[1:-1] for s in spans}
    rows = [r for r in await store.ledger.read(run_id) if r.turn_id not in probes]
    events = [_event(r, roles, markers.get) for r in rows]
    return Record(run_id, spec.title if spec and spec.title else run_id, events)


def _event(
    row: LedgerRow, roles: dict[str, str], marker: Callable[[str], str | None]
) -> RecordEvent:
    cited = [str(c.get("span_id")) for c in row.citations if c.get("span_id")]
    speaker = row.speaker + (f" ({roles[row.speaker]})" if row.speaker in roles else "")
    kind = row.kind
    if row.criterion_id:
        kind += f" {row.criterion_id}"
    if row.value is not None:
        kind += f"={_compact(row.value)}"
    if row.targets:
        kind += f" on {','.join(row.targets)}"
    text = " ".join(row.text.split())
    shown = text if len(text) <= _TEXT_CAP else text[: _TEXT_CAP - 1] + "… (text continues)"
    parts = [row.event_id, speaker, kind, row.verification, shown or "(no text)"]
    markers = [m for m in (marker(s) for s in cited) if m]
    if markers:
        parts.append("cites " + ",".join(dict.fromkeys(markers)))
    return RecordEvent(row.event_id, row.seq, " | ".join(parts), row.text, frozenset(cited))


def _compact(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))
    return text if len(text) <= _VALUE_CAP else text[: _VALUE_CAP - 1] + "…"


def render_record(record: Record, budget_tokens: int, pinned: Collection[str]) -> RenderedRecord:
    """The RECORD section within ``budget_tokens``, its coverage, and the shown events."""
    total = len(record.events)
    header = (
        f"The run {record.title!r} recorded {total} events, one per line: id | speaker (role) | "
        "kind | verification | text | cited spans. These say what participants said, not "
        "what the source establishes. To cite one, set event_id to its id."
    )
    chosen = _fit(record.events, budget_tokens - estimate_tokens(header) - 40, set(pinned))
    if len(chosen) == total:
        coverage = f"all {total} events"
    else:
        coverage = (
            f"{len(chosen)} of {total} events: those citing the passage asked about, "
            "then the most recent"
        )
        header += f" Only {coverage} are shown; make no claim about the others."
    shown = sorted(chosen, key=lambda e: e.seq)
    body = "\n".join(e.line for e in shown) or "(no events)"
    return RenderedRecord(f"{header}\n\n{body}", coverage, {e.event_id: e.text for e in shown})


def _fit(events: Sequence[RecordEvent], budget: int, pinned: set[str]) -> list[RecordEvent]:
    costs = [estimate_tokens(e.line) + 1 for e in events]
    if sum(costs) <= budget:
        return list(events)
    order = sorted(
        range(len(events)), key=lambda i: (not (events[i].span_ids & pinned), -events[i].seq)
    )
    chosen: list[RecordEvent] = []
    used = 0
    for i in order:
        if used + costs[i] <= budget:
            chosen.append(events[i])
            used += costs[i]
    return chosen
