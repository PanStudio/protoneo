"""What the reviewer must judge for themselves before they sign, and what their signature covers.

The panel reads one paper. It cannot run an artifact, follow a proof to the end, or know
what other work showed, and some of its quotes do not match the text. ``verify_items``
lists those few things, each tied to the passage or the answer it concerns, so the
reviewer can check them or sign knowing they did not. ``digest`` fixes what an approval
covers, so a change after it shows.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel

from apps.review.programs import FormField
from apps.review.worksheet.model import (
    Answer,
    Approval,
    CitationView,
    FieldState,
    Ruling,
    StoredWorksheet,
)

__all__ = ["VerifyItem", "counts", "digest", "export_current", "export_digest", "verify_items"]

Kind = Literal["audit", "quote", "numbers", "external", "artifact", "proof"]

_PER_KIND = {"audit": 6, "quote": 6, "numbers": 3, "external": 4, "artifact": 3, "proof": 3}
_HOSTS = (
    r"github\.com|gitlab\.com|bitbucket\.org|zenodo\.org|figshare\.com|huggingface\.co"
    r"|osf\.io|codeocean\.com|doi\.org/10\.5281|software\.heritage|kaggle\.com"
)
_URL = re.compile(rf"https?://(?:www\.)?(?:{_HOSTS})[^\s)\]}}>,;]*", re.I)
# A PDF's line break splits a long URL after a slash ("https://github.com/uber/ tanager .").
# The tail joins only when the sentence ends on it, so ".../uber/ under the license" stays.
_URL_TAIL = re.compile(r"\s+([\w~%/-]+(?:\.[\w~%/-]+)*)(?=\s*(?:[.,;:)\]]|$))")
_RELEASE = re.compile(
    r"\b(source code|our code|the code|artifacts?|implementation|data ?sets?|traces)\b"
    r"[^.]{0,80}\b(is|are|will be|has been|have been)\s+(publicly\s+)?"
    r"(available|released|open[- ]sourced?)\b",
    re.I,
)
_PROOF = re.compile(r"^\s*(Theorem|Lemma|Proposition|Corollary)\s+(\d+(?:\.\d+)*)", re.I)
_OTHER_WORK = re.compile(
    r"\b(prior|previous|existing|related|earlier|recent) (work|works|studies|systems|approaches"
    r"|methods|papers)\b|\bet al\.|\bstate[- ]of[- ]the[- ]art\b|\bwell[- ]known\b"
    r"|\b(has|have) (already )?been (shown|proposed|studied|done|explored)\b",
    re.I,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'])")
_LIST_MARK = re.compile(r"^\s*(?:[-*•]|\d+[.)]|\(?[a-z]\))\s+")
_BACK_MATTER = re.compile(r"^(references|bibliography|acknowledg)", re.I)


class VerifyItem(BaseModel):
    item_id: str
    kind: Kind
    title: str
    detail: str
    span_id: str | None = None
    event_id: str | None = None
    field_ids: list[str] = []
    """The answers that rest on it."""


def _clip(text: str, n: int = 220) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _short_hash(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:10]


def _quotes(citations: Mapping[str, Sequence[CitationView]]) -> list[VerifyItem]:
    found: dict[str, VerifyItem] = {}
    for field_id, cites in citations.items():
        for c in cites:
            if c.verification == "verified" or not c.span_id:
                continue
            key = f"quote:{c.span_id}"
            item = found.get(key)
            if item is None:
                unchecked = c.verification == "not_checked"
                found[key] = item = VerifyItem(
                    item_id=key, kind="quote",
                    title="A quote nobody checked" if unchecked
                    else "A quote that does not match the paper",
                    detail=_clip(c.quote), span_id=c.span_id, event_id=c.event_id,
                )  # fmt: skip
            if field_id not in item.field_ids:
                item.field_ids.append(field_id)
    return list(found.values())


def _numbers(
    citations: Mapping[str, Sequence[CitationView]], events: Mapping[str, Any]
) -> list[VerifyItem]:
    by_event: dict[str, list[str]] = {}
    for field_id, cites in citations.items():
        for c in cites:
            if c.event_id:
                by_event.setdefault(c.event_id, [])
                if field_id not in by_event[c.event_id]:
                    by_event[c.event_id].append(field_id)
    out: list[VerifyItem] = []
    for event_id, field_ids in by_event.items():
        event = events.get(event_id)
        if event is None:
            continue
        numbers = [str(n) for n in (event.ext.get("unsupported_numbers") or [])]
        if not numbers:
            continue
        out.append(VerifyItem(
            item_id=f"numbers:{event_id}", kind="numbers",
            title="Numbers the paper's text does not show",
            detail=f"{', '.join(numbers[:4])} — {_clip(event.text, 180)}",
            event_id=event_id, field_ids=field_ids,
        ))  # fmt: skip
    return out


def _sentences(text: str) -> Iterator[str]:
    """An answer's sentences; a list item or a line ends one, and its marker is not part of it."""
    for line in text.splitlines():
        for sentence in _SENTENCE.split(_LIST_MARK.sub("", line)):
            if sentence.strip():
                yield sentence.strip()


def _external(answers: Mapping[str, str]) -> list[VerifyItem]:
    out: list[VerifyItem] = []
    for field_id, text in answers.items():
        for sentence in _sentences(text):
            if _OTHER_WORK.search(sentence):
                out.append(VerifyItem(
                    item_id=f"external:{field_id}:{_short_hash(sentence)}",
                    kind="external", title="A claim about other work",
                    detail=_clip(sentence), field_ids=[field_id],
                ))  # fmt: skip
    return out


def _in_back_matter(span: Any) -> bool:
    return any(_BACK_MATTER.match(s.strip()) for s in span.locator.section_path)


def _artifacts(spans: Iterable[Any]) -> list[VerifyItem]:
    out: list[VerifyItem] = []
    seen: set[str] = set()
    for span in spans:
        if _in_back_matter(span):
            continue
        url = _URL.search(span.text)
        claim = None if url else _RELEASE.search(span.text)
        if url is None and claim is None:
            continue
        what = _whole_url(span.text, url) if url else claim.group(0)  # type: ignore[union-attr]
        if what.lower() in seen:
            continue
        seen.add(what.lower())
        out.append(VerifyItem(
            item_id=f"artifact:{span.span_id}", kind="artifact",
            title="An artifact the panel could not run", detail=_clip(what, 160),
            span_id=span.span_id,
        ))  # fmt: skip
    # A URL cut at a slash that the paper also gives whole is the same artifact.
    whole = {i.detail.lower().rstrip("/") for i in out}

    def cut(item: VerifyItem) -> bool:
        stem = f"{item.detail.lower().rstrip('/')}/"
        return any(w.startswith(stem) for w in whole)

    return [i for i in out if not cut(i)]


def _whole_url(text: str, url: re.Match[str]) -> str:
    what = url.group(0)
    if what.endswith("/") and (tail := _URL_TAIL.match(text, url.end())):
        what += tail.group(1)
    return what.rstrip(".")


def _proofs(spans: Iterable[Any]) -> list[VerifyItem]:
    out: list[VerifyItem] = []
    seen: set[str] = set()
    for span in spans:
        m = _PROOF.match(span.text)
        if m is None or _in_back_matter(span):
            continue
        name = f"{m.group(1).capitalize()} {m.group(2)}"
        if name in seen:
            continue
        seen.add(name)
        out.append(VerifyItem(
            item_id=f"proof:{span.span_id}", kind="proof", title=f"The proof of {name}",
            detail=_clip(span.text, 200), span_id=span.span_id,
        ))  # fmt: skip
    return out


def _audit(findings: Sequence[Any], answers: Mapping[str, str]) -> list[VerifyItem]:
    """Major audit findings no repair settled, while the text they name still stands: a
    finding about words the reviewer has since changed no longer applies."""
    out = []
    for i, f in enumerate(findings):
        excerpt = " ".join(str(f.review_excerpt).split()).strip(" .…\"'")
        fields = [k for k, text in answers.items() if excerpt and excerpt in " ".join(text.split())]
        if excerpt and not fields:
            continue
        where = f' The paper: "{_clip(f.source_quote, 160)}"' if f.source_quote else ""
        out.append(VerifyItem(
            item_id=f"audit:{i}", kind="audit", title=_clip(f.explanation or f.type, 120),
            detail=(f'"{_clip(excerpt, 160)}" ({f.type.replace("_", " ")}).' if excerpt
                    else f"Not raised in the review ({f.type.replace('_', ' ')}).") + where,
            span_id=f.span or None, field_ids=fields,
        ))  # fmt: skip
    return out


def verify_items(
    *,
    citations: Mapping[str, Sequence[CitationView]],
    answers: Mapping[str, str],
    events: Mapping[str, Any],
    spans: Sequence[Any],
    audit: Sequence[Any] = (),
) -> list[VerifyItem]:
    """What the reviewer should check themselves, most binding first: what the audit of the
    draft left unresolved, quotes and numbers their answers rest on, then their claims
    about other work, then the paper's artifacts and proofs. ``answers`` holds each text
    answer as it stands, the reviewer's or the draft; ``audit`` the unresolved major
    findings of the audit of the current draft."""
    groups: list[tuple[Kind, list[VerifyItem]]] = [
        ("audit", _audit(audit, answers)), ("quote", _quotes(citations)),
        ("numbers", _numbers(citations, events)),
        ("external", _external(answers)), ("artifact", _artifacts(spans)),
        ("proof", _proofs(spans)),
    ]  # fmt: skip
    return [item for kind, group in groups for item in group[: _PER_KIND[kind]]]


def digest(
    states: Mapping[str, FieldState],
    rulings: Mapping[str, Ruling],
    checked: Iterable[str] | None = None,
) -> str:
    """A hash of the answers, rulings and ticked checks as they stand. Without
    ``checked``, the hash a signature carried before the ticks were covered."""
    body: dict[str, Any] = {
        "answers": {k: s.value for k, s in sorted(states.items()) if s.value is not None},
        "rulings": {k: r.side for k, r in sorted(rulings.items())},
    }
    if checked is not None:
        body["checked"] = sorted(checked)
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def export_digest(states: Mapping[str, FieldState], rulings: Mapping[str, Ruling]) -> str:
    """A hash of what an export carries: the answers, and each ruling with its note."""
    body = {
        "answers": {k: s.value for k, s in sorted(states.items()) if s.value is not None},
        "rulings": {k: [r.side, r.note] for k, r in sorted(rulings.items())},
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def snapshot_id(full: str) -> str:
    """The short form of an export digest that the file and the document print."""
    return full[:12]


def export_current(sheet: StoredWorksheet) -> bool:
    """Whether the last export still holds the answers and rulings as they stand."""
    if sheet.exported_digest is None:
        return False
    return sheet.exported_digest == export_digest(sheet.states, sheet.rulings)


def signed_as_it_stands(
    approval: Approval,
    states: Mapping[str, FieldState],
    rulings: Mapping[str, Ruling],
    checked: Iterable[str],
) -> bool:
    """Whether the review still reads as signed: no answer, ruling or tick changed
    since. The signed review lists the ticks, so changing one asks for a new signature;
    a signature made before ticks were covered is held to its answers and rulings."""
    return approval.digest in (digest(states, rulings, checked), digest(states, rulings))


def counts(
    fields: Sequence[FormField],
    states: Mapping[str, FieldState],
    drafts: Mapping[str, str],
    rulings: Mapping[str, Ruling],
    items: Sequence[VerifyItem],
    checked: Mapping[str, str],
) -> dict[str, int]:
    """What an approval covers, by how each answer became the reviewer's."""
    out = {"accepted": 0, "edited": 0, "written": 0, "rated": 0}
    for f in fields:
        state = states.get(f.field_id, FieldState())
        value: Answer | None = state.value
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        if f.kind != "text":
            out["rated"] += 1
        elif state.origin == "panel":
            out["accepted"] += 1
        elif f.field_id in drafts:
            out["edited"] += 1
        else:
            out["written"] += 1
    ids = {i.item_id for i in items}
    out["ruled"] = len(rulings)
    out["checked"] = len(ids & checked.keys())
    out["unchecked"] = len(ids - checked.keys())
    return out
