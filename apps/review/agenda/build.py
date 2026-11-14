"""What the panel prepares for the chair at the gate: a pure function of the record.

An agenda item is something the chair may want argued: a criterion the panel split on, a
seat's case for rejection, a critical weakness, or a claim its quotes do not hold.
Items carry the events behind them and the seats they would go to. Nothing here calls a
model, so the agenda is instant and identical on every read.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from apps.review.policy.policy import REJECT_CASE
from protoneo.sdk import Criterion, LedgerEvent, LedgerState

__all__ = ["AgendaItem", "AgendaKind", "build_agenda"]

AgendaKind = Literal["contested", "reject_case", "weakness", "unverified"]
_ORDER: dict[str, int] = {"contested": 0, "reject_case": 1, "weakness": 2, "unverified": 3}
MAX_ITEMS = 14


class AgendaItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    item_id: str
    kind: AgendaKind
    title: str
    detail: str
    criterion_id: str | None = None
    event_ids: list[str] = []
    speakers: list[str] = []
    """The seats behind the item, for the UI to label."""
    ask: list[str] = []
    """The seats the item goes to if the chair picks it."""
    span_id: str | None = None
    quote: str = ""
    selected: bool = False
    """Picked by default: the items most likely to change the decision."""
    qualifier: str = ""
    """The clause one of the item's quotes stops before, such as "but neither fully
    supports...": the authors' own limit on the words the case quotes."""


def _contested(
    ledger: LedgerState, criteria: Sequence[Criterion], threshold: float
) -> list[AgendaItem]:
    by_id = {c.criterion_id: c for c in criteria}
    items = []
    for crux in ledger.cruxes(list(criteria), threshold):
        if crux.kind != "criterion" or crux.criterion_id is None:
            continue
        criterion = by_id[crux.criterion_id]
        spread = ", ".join(f"{v}" for v in sorted(set(crux.values.values()), key=str))
        items.append(AgendaItem(
            item_id=f"contested:{crux.criterion_id}", kind="contested",
            title=f"{criterion.title}: the panel gave {spread}",
            detail="The seats disagree. Ask the ones furthest apart what would change their score.",
            criterion_id=crux.criterion_id, speakers=sorted(crux.values),
            ask=sorted(crux.extremes), selected=crux.spread >= threshold,
        ))  # fmt: skip
    return items


def _claims(
    ledger: LedgerState, panel: Sequence[str], tag: str, kind: AgendaKind,
    spans: Mapping[str, str],
) -> list[AgendaItem]:  # fmt: skip
    out = []
    for ev in ledger.events:
        if ev.kind != "claim" or tag not in ev.tags or not ledger.is_valid(ev.event_id):
            continue
        if tag == REJECT_CASE:
            title = f"Case for rejection: {_clip(ev.text, 90)}"
            ask = [p for p in panel if p != ev.speaker]
        else:
            title = f"Critical weakness: {_clip(ev.text, 90)}"
            ask = [ev.speaker]
        cite = ev.citations[0] if ev.citations else None
        qualifier = _qualifier(ev, spans)
        detail = ev.text
        if qualifier:
            detail += f'\n\nIts quote stops before the authors\' qualifier: "{qualifier}"'
        out.append(AgendaItem(
            item_id=f"{kind}:{ev.event_id}", kind=kind, title=title, detail=detail,
            event_ids=[ev.event_id], speakers=[ev.speaker], ask=ask,
            span_id=cite.span_id if cite else None, quote=cite.quote if cite else "",
            qualifier=qualifier,
        ))  # fmt: skip
    return out


_QUALIFIERS = frozenset({
    "but", "however", "yet", "although", "though", "except", "unless", "whereas",
    "nevertheless", "nonetheless",
})  # fmt: skip
_WORD = re.compile(r"\w+")
_TAIL = 4
_CLAUSE_WORDS = 30


def _qualifier(ev: LedgerEvent, spans: Mapping[str, str]) -> str:
    for cite in ev.citations:
        cut = cut_qualifier(cite.quote, spans.get(cite.span_id or "", ""))
        if cut:
            return cut
    return ""


def cut_qualifier(quote: str, text: str) -> str:
    """The authors' next clause when it opens with a qualifier such as "but" or "however"
    right where ``quote`` stops in ``text``; empty when it does not.

    A quote cut there keeps the authors' concession and drops their point, as in quoting
    "Fold provides some support for dynamic task graphs" without "but neither fully
    supports...", or prior work's strengths without the next sentence's "However, compared
    to Auk...". The quote's last words locate it in the span.
    """
    tail = [w.lower() for w in _WORD.findall(quote)][-_TAIL:]
    words = list(_WORD.finditer(text))
    lowered = [m.group().lower() for m in words]
    n = len(tail)
    for i in range(len(lowered) - n + 1 if n else 0):
        if lowered[i : i + n] != tail:
            continue
        at = i + n - 1 if tail[-1] in _QUALIFIERS else i + n
        if at < len(words) and lowered[at] in _QUALIFIERS:
            clause = text[words[at].start() :]
            end = re.search(r"[.;](\s|$)", clause)
            clause = " ".join(clause[: end.start() if end else None].split())
            parts = clause.split()
            return clause if len(parts) <= _CLAUSE_WORDS else " ".join(parts[:_CLAUSE_WORDS]) + "…"
    return ""


def _unverified(ledger: LedgerState) -> list[AgendaItem]:
    out = []
    for ev in ledger.events:
        if ev.kind not in ("claim", "evidence") or ev.verification == "verified":
            continue
        if not ev.citations or not ledger.is_valid(ev.event_id):
            continue
        title, detail = _why_untrusted(ev)
        # Show the quote that failed, not a matching one beside it.
        cite = next((c for c in ev.citations if c.status != "verified"), ev.citations[0])
        out.append(AgendaItem(
            item_id=f"unverified:{ev.event_id}", kind="unverified", title=title, detail=detail,
            event_ids=[ev.event_id], speakers=[ev.speaker], ask=[ev.speaker],
            span_id=cite.span_id, quote=cite.quote,
        ))  # fmt: skip
    return out


_UNTRUSTED = (
    "so the synthesis excludes it unless another panelist supports it with a verified quote."
)


def _why_untrusted(ev: LedgerEvent) -> tuple[str, str]:
    """Title and detail naming what failed: a quote, or a number every quote matched without."""
    numbers = ev.ext.get("unsupported_numbers") or []
    if numbers and all(c.status == "verified" for c in ev.citations):
        stated = ", ".join(str(n) for n in numbers)
        return (
            f"Number not in the quote: {_clip(ev.text, 90)}",
            f"The claim states {stated}, which its quoted words do not contain, {_UNTRUSTED}",
        )
    return f"Quote failed the check: {_clip(ev.text, 90)}", f"{_failed_quotes(ev)}, {_UNTRUSTED}"


def _failed_quotes(ev: LedgerEvent) -> str:
    total = len(ev.citations)
    failed = sum(c.status != "verified" for c in ev.citations)
    if total == 1:
        return "This claim's quote does not match the paper"
    if failed == total:
        return f"None of this claim's {total} quotes matches the paper"
    if failed == 1:
        return f"One of this claim's {total} quotes does not match the paper"
    return f"{failed} of this claim's {total} quotes do not match the paper"


def _critical(
    ledger: LedgerState, panel: Sequence[str], spans: Mapping[str, str]
) -> list[AgendaItem]:
    found = _claims(ledger, panel, "weakness", "weakness", spans)
    by_event = {i.event_ids[0]: i for i in found}
    keep = []
    for event_id, item in by_event.items():
        ev = ledger.event(event_id)
        if REJECT_CASE not in ev.tags and ev.ext.get("review", {}).get("severity") == "critical":
            keep.append(item)
    return keep


def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def build_agenda(
    ledger: LedgerState, criteria: Sequence[Criterion], panel: Sequence[str],
    *, crux_threshold: float = 0.25, spans: Mapping[str, str] | None = None,
) -> list[AgendaItem]:  # fmt: skip
    """The chair's agenda, most decision-relevant first. The case for rejection from the
    seat that scored lowest is picked by default, since the panel most needs to answer it.
    ``spans`` maps span IDs to their text, so a quote cut before its qualifier shows."""
    spans = spans or {}
    rejections = _claims(ledger, panel, REJECT_CASE, "reject_case", spans)
    items = [
        *_contested(ledger, criteria, crux_threshold), *rejections,
        *_critical(ledger, panel, spans), *_unverified(ledger),
    ]  # fmt: skip
    items.sort(key=lambda i: _ORDER[i.kind])
    kept = items[:MAX_ITEMS]
    lowest = _lowest_case(ledger, criteria, rejections)
    if lowest is not None and not any(i.item_id == lowest for i in kept):
        return kept
    return [i.model_copy(update={"selected": i.selected or i.item_id == lowest}) for i in kept]


def _lowest_case(
    ledger: LedgerState, criteria: Sequence[Criterion], rejections: Sequence[AgendaItem]
) -> str | None:
    """The rejection case of the seat whose current scores sit lowest on their scales.

    Each seat scores only its own criteria (D-38), so seats compare by the mean of their
    current stances, each placed in [0, 1] by its criterion's scale. Ties go to the lower
    participant ID; a case from a seat with no ordered score is the fallback. A case whose
    quote or numbers failed the check, or whose quote stops before the authors' qualifier, is
    passed over while a checked case exists, so the debate the human gets by default argues
    something the paper says.
    """
    checked = [
        r for r in rejections
        if ledger.event(r.event_ids[0]).verification == "verified" and not r.qualifier
    ]  # fmt: skip
    rejections = checked or list(rejections)
    if not rejections:
        return None
    first_case: dict[str, str] = {}
    for r in rejections:
        first_case.setdefault(r.speakers[0], r.item_id)
    means = []
    for seat in sorted(first_case):
        scores = _positions(ledger, criteria, seat)
        if scores:
            means.append((sum(scores) / len(scores), seat))
    if not means:
        return rejections[0].item_id
    return first_case[min(means)[1]]


def _positions(ledger: LedgerState, criteria: Sequence[Criterion], seat: str) -> list[float]:
    out = []
    for criterion in criteria:
        stance = ledger.current_stance(seat, criterion.criterion_id)
        if stance is None or stance.value is None or not criterion.scale.ordered:
            continue
        try:
            out.append(criterion.scale.normalize(stance.value))
        except ValueError:
            continue
    return out
