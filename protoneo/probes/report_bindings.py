"""Binding resolution and record selectors for reports (I-10).

Every value placed in ``Report.structured`` comes from here, copied from
``system`` decision events or from ``RunMetrics``. Selectors also render the
record as plain text for writer prompts, so the prose and the structured
fields read the same ledger state.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from typing import Any

from protoneo.core.spec import Criterion, RunSpec
from protoneo.ledger.cruxes import DEFAULT_CRUX_THRESHOLD, Crux
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.ledger.views import SYSTEM_SPEAKER
from protoneo.probes.metrics import RunMetrics
from protoneo.probes.report_types import FieldBinding, Selector, parse_selector
from protoneo.sources.verify import UNSUPPORTED_NUMBERS_KEY

__all__ = [
    "get_path",
    "latest_decision",
    "overlay_paths",
    "refresh_labels",
    "render_selectors",
    "resolve_bindings",
    "role_labels",
    "select",
    "set_path",
]


# Dotted paths


def get_path(data: Mapping[str, Any], path: str) -> Any:
    """The value at ``path``, or ``KeyError`` naming the first missing part."""
    node: Any = data
    for part in path.split("."):
        if not isinstance(node, Mapping) or part not in node:
            raise KeyError(f"{path!r}: no {part!r}")
        node = node[part]
    return node


def set_path(data: dict[str, Any], path: str, value: Any) -> None:
    """Set ``path`` in ``data``, creating intermediate objects."""
    *parents, leaf = path.split(".")
    node = data
    for part in parents:
        child = node.get(part)
        if not isinstance(child, dict):
            child = node[part] = {}
        node = child
    node[leaf] = value


def overlay_paths(
    fresh: dict[str, Any], previous: Mapping[str, Any], paths: Sequence[str]
) -> dict[str, Any]:
    """``fresh`` with each of ``paths`` copied from ``previous`` where it exists there."""
    out = copy.deepcopy(fresh)
    for path in paths:
        try:
            value = get_path(previous, path)
        except KeyError:
            continue
        set_path(out, path, copy.deepcopy(value))
    return out


# Record items


def role_labels(spec: RunSpec) -> dict[str, str]:
    """Participant roles for display, with the ID appended when two share a role."""
    roles = [p.role for p in spec.participants]
    return {
        p.participant_id: p.role if roles.count(p.role) == 1 else f"{p.role} ({p.participant_id})"
        for p in spec.participants
    } | {SYSTEM_SPEAKER: SYSTEM_SPEAKER}


def latest_decision(state: LedgerState, criterion_id: str) -> LedgerEvent | None:
    """The latest kernel (``system``) decision on the criterion."""
    found: LedgerEvent | None = None
    for ev in state.events:
        if (
            ev.kind == "decision"
            and ev.speaker == SYSTEM_SPEAKER
            and ev.criterion_id == criterion_id
        ):
            found = ev
    return found


def _event_item(ev: LedgerEvent, labels: Mapping[str, str]) -> dict[str, Any]:
    item: dict[str, Any] = {
        "event_id": ev.event_id, "kind": ev.kind,
        "speaker": labels.get(ev.speaker, ev.speaker), "text": ev.text,
        "criterion_id": ev.criterion_id, "value": ev.value, "tags": list(ev.tags),
        "verification": ev.verification,
        "citations": [c.model_dump(mode="json") for c in ev.citations],
    }  # fmt: skip
    if missing := ev.ext.get(UNSUPPORTED_NUMBERS_KEY):
        item[UNSUPPORTED_NUMBERS_KEY] = list(missing)
    return item


def _note_item(ev: LedgerEvent, labels: Mapping[str, str]) -> dict[str, Any]:
    """A note with its app detail passed through unread, for a writer to follow."""
    return _event_item(ev, labels) | {"detail": copy.deepcopy(dict(ev.ext))}


def _decision_item(criterion: Criterion, ev: LedgerEvent | None) -> dict[str, Any]:
    item: dict[str, Any] = {"criterion_id": criterion.criterion_id, "title": criterion.title}
    if ev is None:
        return item | {"status": "no_decision", "value": None, "label": None, "method": None,
                       "event_id": None}  # fmt: skip
    value = ev.value
    return item | {
        "status": "decided" if value is not None else "unresolved",
        "value": value,
        "label": criterion.scale.label_for(value) if value is not None else None,
        "method": ev.ext.get("method"),
        "event_id": ev.event_id,
    }


def _crux_item(crux: Crux, state: LedgerState, labels: Mapping[str, str]) -> dict[str, Any]:
    if crux.kind == "criterion":
        return {"kind": "criterion", "criterion_id": crux.criterion_id, "spread": crux.spread,
                "values": {labels.get(p, p): v for p, v in crux.values.items()}}  # fmt: skip
    assert crux.event_id is not None
    item = _event_item(state.event(crux.event_id), labels)
    item["open_items"] = [_event_item(state.event(i), labels) for i in crux.open_items]
    return item | {"kind": "claim"}


def select(selector: Selector, state: LedgerState, spec: RunSpec) -> list[dict[str, Any]]:
    """The record items a selector names, as JSON-ready dicts."""
    labels = role_labels(spec)
    if selector.name == "decisions":
        return [_decision_item(c, latest_decision(state, c.criterion_id)) for c in spec.criteria]
    if selector.name == "cruxes":
        cruxes = state.cruxes(spec.criteria, DEFAULT_CRUX_THRESHOLD)
        return [_crux_item(c, state, labels) for c in cruxes]
    if selector.name == "stance_history":
        return [_event_item(e, labels) for e in state.events if e.kind == "stance"]
    if selector.name == "notes":
        # The newest note with the tag stands for the others: a reopened debate writes a
        # new one, and the earlier ones describe a record that has moved on.
        notes = [e for e in state.events if e.kind == "note" and selector.tag in e.tags]
        return [_note_item(notes[-1], labels)] if notes else []
    tags = {selector.tag} if selector.tag is not None else None
    # Rule 6: a claim whose quote failed the check reaches a report only when another
    # participant backs it with a verified citation.
    claims = state.valid_claims(tags=tags, trusted_only=True)
    return [_event_item(e, labels) for e in claims]


# Bindings


def _resolve(b: FieldBinding, state: LedgerState, spec: RunSpec, metrics: Mapping[str, Any]) -> Any:
    if b.source == "metric":
        try:
            return copy.deepcopy(get_path(metrics, b.ref))
        except KeyError as exc:
            raise ValueError(f"binding {b.field!r}: unknown metric {exc.args[0]}") from exc
    if b.source == "event_list":
        return select(parse_selector(b.ref), state, spec)
    criterion = spec.criterion(b.ref)
    ev = latest_decision(state, b.ref)
    if b.source == "decision":
        return _decision_item(criterion, ev)
    return dict(ev.ext.get("distribution", {})) if ev is not None else {}


def refresh_labels(
    structured: dict[str, Any], bindings: Sequence[FieldBinding], spec: RunSpec
) -> None:
    """Recompute each decision field's ``label`` from its value, after a human edit."""
    for b in bindings:
        if b.source != "decision":
            continue
        try:
            item = get_path(structured, b.field)
        except KeyError:
            continue
        if isinstance(item, dict) and "value" in item:
            value, scale = item["value"], spec.criterion(b.ref).scale
            item["label"] = scale.label_for(value) if value is not None else None


def resolve_bindings(
    bindings: Sequence[FieldBinding], state: LedgerState, spec: RunSpec, metrics: RunMetrics
) -> dict[str, Any]:
    """``structured`` for a report: each binding's field set from the record, nothing else."""
    dumped = metrics.model_dump(mode="json")
    out: dict[str, Any] = {}
    for b in bindings:
        set_path(out, b.field, _resolve(b, state, spec, dumped))
    return out


# Prompt text


def _value_text(value: Any, label: Any) -> str:
    return f"{value} ({label})" if label and str(label) != str(value) else str(value)


def _event_line(item: Mapping[str, Any]) -> str:
    missing = item.get(UNSUPPORTED_NUMBERS_KEY)
    status = item["verification"] + (
        f"; numbers not found in its quotes: {', '.join(missing)}" if missing else ""
    )
    head = f"- {item['event_id']} [{item['speaker']}] ({status})"
    if item.get("tags"):
        head += " " + " ".join(f"#{t}" for t in item["tags"])
    if item.get("criterion_id") is not None and item.get("value") is not None:
        head += f" {item['criterion_id']}={item['value']}"
    cites = "; ".join(
        f'{c.get("span_id") or c.get("event_id")} "{c.get("quote", "")}" ({c.get("status")})'
        for c in item.get("citations", [])
    )
    text = " ".join(str(item.get("text", "")).split())
    return f"{head}: {text}" + (f" | cites {cites}" if cites else "")


def _lines(selector: Selector, items: list[dict[str, Any]], spec: RunSpec,
           state: LedgerState) -> list[str]:  # fmt: skip
    labels = role_labels(spec)
    if selector.name == "decisions":
        out = []
        for d in items:
            ev = latest_decision(state, d["criterion_id"])
            dist = ev.ext.get("distribution", {}) if ev is not None else {}
            spread = ", ".join(f"{labels.get(p, p)}={v}" for p, v in dist.items()) or "none"
            value = _value_text(d["value"], d["label"])
            out.append(f"- {d['criterion_id']} ({d['title']}): {d['status']}, value {value}, "
                       f"method {d['method']}; stances: {spread}")  # fmt: skip
        return out
    if selector.name == "cruxes":
        out = []
        for c in items:
            if c["kind"] == "criterion":
                vals = ", ".join(f"{k}={v}" for k, v in c["values"].items())
                out.append(f"- criterion {c['criterion_id']}: spread {c['spread']:.2f}; {vals}")
            else:
                out.append(_event_line(c) + " | disputed by:")
                out += ["  " + _event_line(o) for o in c["open_items"]]
        return out
    if selector.name == "notes":
        return [
            _event_line(i) + (f"\n  detail: {json.dumps(i['detail'], sort_keys=True)}"
                              if i.get("detail") else "")
            for i in items
        ]  # fmt: skip
    return [_event_line(i) for i in items]


def render_selectors(selectors: Sequence[str], state: LedgerState, spec: RunSpec) -> str:
    """The record content named by ``selectors`` as plain prompt text."""
    blocks = []
    for text in selectors:
        selector = parse_selector(text)
        items = select(selector, state, spec)
        body = "\n".join(_lines(selector, items, spec, state)) if items else "(none)"
        blocks.append(f"[{text}]\n{body}")
    return "\n\n".join(blocks)
