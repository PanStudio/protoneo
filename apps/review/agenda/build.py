"""What the panel prepares for the chair at the gate: a pure function of the record.

An agenda item is something the chair may want argued: a criterion the panel split on, a
concern a score rests on, a strength a score rests on, or a claim its quotes do not hold.
The decisive objection and the strongest favorable claim are tested alike, so the debate
does not argue only one side. The same concern from several seats is one item that keeps
every seat and event behind it: repetition is not independent evidence. Runs recorded
before policy version 2 also carry each seat's case for rejection, which still shows.
Nothing here calls a model, so the agenda is instant and identical on every read.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from apps.review.policy.policy import REJECT_CASE
from protoneo.sdk import Criterion, LedgerEvent, LedgerState

__all__ = ["AgendaItem", "AgendaKind", "build_agenda"]

AgendaKind = Literal["contested", "weakness", "strength", "reject_case", "unverified"]
_ORDER: dict[str, int] = {
    "contested": 0, "weakness": 1, "strength": 2, "reject_case": 3, "unverified": 4,
}  # fmt: skip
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
            detail="The seats disagree. Ask the ones furthest apart which evidence their score "
            "rests on and whether the other side's strongest point holds.",
            criterion_id=crux.criterion_id, speakers=sorted(crux.values),
            ask=sorted(crux.extremes), selected=crux.spread >= threshold,
        ))  # fmt: skip
    return items


def _item(
    kind: AgendaKind, title: str, events: Sequence[LedgerEvent], ask: list[str],
    spans: Mapping[str, str], detail: str = "",
) -> AgendaItem:  # fmt: skip
    """One item for ``events``: the first is the one shown, the rest are the same point
    from other seats, kept for provenance."""
    lead = events[0]
    cite = lead.citations[0] if lead.citations else None
    qualifier = next((q for ev in events if (q := _qualifier(ev, spans))), "")
    text = lead.text + (f"\n\n{detail}" if detail else "")
    if qualifier:
        text += f'\n\nIts quote stops before the authors\' qualifier: "{qualifier}"'
    speakers = list(dict.fromkeys(ev.speaker for ev in events))
    return AgendaItem(
        item_id=f"{kind}:{lead.event_id}", kind=kind, title=f"{title}: {_clip(lead.text, 90)}",
        detail=text, event_ids=[ev.event_id for ev in events], speakers=speakers,
        ask=ask or speakers, span_id=cite.span_id if cite else None,
        quote=cite.quote if cite else "", qualifier=qualifier,
    )  # fmt: skip


def _reject_cases(
    ledger: LedgerState, panel: Sequence[str], spans: Mapping[str, str]
) -> list[AgendaItem]:
    """Cases for rejection that policy version 1 recorded; new runs carry none."""
    return [
        _item("reject_case", "Case for rejection", [ev], [p for p in panel if p != ev.speaker],
              spans)
        for ev in ledger.events
        if ev.kind == "claim" and REJECT_CASE in ev.tags and ledger.is_valid(ev.event_id)
    ]  # fmt: skip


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


_WORDS = re.compile(r"[a-z0-9]+(?:[.x%][0-9]+)?")
_STOP = frozenset(
    "the a an of to in and or for on with is are be by as that this it its at from not "
    "than which their paper authors work section table figure".split()
)
_SAME = 0.25


def _words(text: str) -> set[str]:
    return {w for w in _WORDS.findall(text.lower()) if w not in _STOP and len(w) > 2}


def _same_point(a: LedgerEvent, b: LedgerEvent) -> bool:
    """Two claims make the same point when they cite a shared span and share enough of
    their words. Seats on one model phrase one finding in different words."""
    spans_a = {c.span_id for c in a.citations if c.span_id}
    if not spans_a & {c.span_id for c in b.citations if c.span_id}:
        return False
    wa, wb = _words(a.text), _words(b.text)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= _SAME


def _groups(events: Sequence[LedgerEvent]) -> list[list[LedgerEvent]]:
    """``events`` grouped by point, each group in ``events`` order."""
    groups: list[list[LedgerEvent]] = []
    for ev in events:
        home = next((g for g in groups if any(_same_point(ev, x) for x in g)), None)
        if home is None:
            groups.append([ev])
        else:
            home.append(ev)
    return groups


def _named(ledger: LedgerState, criteria: Sequence[Criterion]) -> dict[str, int]:
    """How many current stances rest on each event: the concerns and strengths that set
    a score now, not the ones a seat moved away from."""
    counts: dict[str, int] = {}
    seats = {ev.speaker for ev in ledger.events if ev.kind == "stance"}
    for seat in seats:
        for criterion in criteria:
            stance = ledger.current_stance(seat, criterion.criterion_id)
            for target in stance.targets if stance is not None else []:
                counts[target] = counts.get(target, 0) + 1
    return counts


_RANK = {"critical": 0, "major": 1, "minor": 2}


def _severity(ev: LedgerEvent) -> str:
    return str(ev.ext.get("review", {}).get("severity") or "minor")


def _decisive(
    ledger: LedgerState, criteria: Sequence[Criterion], panel: Sequence[str],
    spans: Mapping[str, str],
) -> tuple[list[AgendaItem], list[AgendaItem]]:  # fmt: skip
    """The concerns and strengths the scores rest on, most decisive first, one item per
    point. A concern qualifies when it is critical or a current score rests on it; a
    strength when a current score rests on it. Each goes to the seats that did not raise
    it, so the other remits check it against the source."""
    named = _named(ledger, criteria)

    def valid(tag: str) -> list[LedgerEvent]:
        return [
            ev for ev in ledger.events
            if ev.kind == "claim" and tag in ev.tags and REJECT_CASE not in ev.tags
            and ledger.is_valid(ev.event_id)
        ]  # fmt: skip

    def rank(group: list[LedgerEvent]) -> tuple[int, int, int]:
        worst = min(_RANK.get(_severity(ev), 2) for ev in group)
        refs = sum(named.get(ev.event_id, 0) for ev in group)
        return (worst, -refs, ledger.event(group[0].event_id).seq)

    concerns = [ev for ev in valid("weakness")
                if _severity(ev) == "critical" or ev.event_id in named]  # fmt: skip
    strengths = [ev for ev in valid("strength") if ev.event_id in named]
    out: list[list[AgendaItem]] = []
    sides: tuple[tuple[AgendaKind, str, list[LedgerEvent]], ...] = (
        ("weakness", "Decisive concern", concerns), ("strength", "Decisive strength", strengths),
    )
    for kind, title, events in sides:
        groups = sorted(_groups(events), key=rank)
        out.append([
            _item(kind, title, g, [p for p in panel if p not in {ev.speaker for ev in g}],
                  spans, _raised_by(g))
            for g in groups
        ])  # fmt: skip
    return out[0], out[1]


def _raised_by(group: list[LedgerEvent]) -> str:
    seats = len({ev.speaker for ev in group})
    if seats < 2:
        return ""
    return f"{seats} seats raised this point. It counts once; each phrasing is kept."


def _checked(items: Sequence[AgendaItem], ledger: LedgerState) -> AgendaItem | None:
    """The first item whose quotes hold and do not stop before a qualifier, else the first."""
    good = [
        i for i in items
        if all(ledger.event(e).verification == "verified" for e in i.event_ids[:1])
        and not i.qualifier
    ]  # fmt: skip
    found = good or list(items)
    return found[0] if found else None


def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def build_agenda(
    ledger: LedgerState, criteria: Sequence[Criterion], panel: Sequence[str],
    *, crux_threshold: float = 0.25, spans: Mapping[str, str] | None = None,
) -> list[AgendaItem]:  # fmt: skip
    """The chair's agenda, most decision-relevant first. The most decisive concern and the
    most decisive strength are picked by default, so the debate tests the case on both
    sides. ``spans`` maps span IDs to their text, so a quote cut before its qualifier shows.
    A run recorded before policy version 2 picks its lowest seat's case for rejection."""
    spans = spans or {}
    concerns, strengths = _decisive(ledger, criteria, panel, spans)
    rejections = _reject_cases(ledger, panel, spans)
    items = [
        *_contested(ledger, criteria, crux_threshold), *concerns, *strengths, *rejections,
        *_unverified(ledger),
    ]  # fmt: skip
    items.sort(key=lambda i: _ORDER[i.kind])
    kept = items[:MAX_ITEMS]
    picks = {
        i.item_id for i in (_checked(concerns, ledger), _checked(strengths, ledger)) if i
    }
    if rejections and not concerns:
        lowest = _lowest_case(ledger, criteria, rejections)
        picks |= {lowest} if lowest else set()
    return [i.model_copy(update={"selected": i.selected or i.item_id in picks}) for i in kept]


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
