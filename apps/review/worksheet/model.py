"""What a worksheet stores for each field and what it shows.

Only the human's part is stored. A panel draft is read from the report each time, so it
cannot go stale, and it becomes the human's only when they confirm it, which freezes
the text they saw (rule 9).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field

from apps.review.linklings import resolve_option
from apps.review.programs import FormField
from protoneo.sdk import Conflict, ValidationFailed

Answer = str | bool
Origin = Literal["panel", "you"]
Status = Literal["draft", "ready", "exported"]
Side = Literal["higher", "lower", "holds", "falls", "neither"]
"""A ruling on a crux: a split score sides with its higher or lower camp, a disputed claim
holds or falls, and ``neither`` records that the reviewer read both and took neither."""


class CitationView(BaseModel):
    span_id: str
    quote: str
    verification: str
    event_id: str | None = None
    """The panel's ledger event the section cited, when it cited one rather than a span."""


class Suggestion(BaseModel):
    """A revised section the report writer returned. It never enters ``value`` by itself."""

    text: str
    requested_at: str
    citations: list[CitationView] = []
    base_sha: str | None = None
    """``text_sha`` of the text the writer was sent; None on suggestions stored before it."""
    stale: bool = False
    """Set on read: the field's text is no longer the one the writer rewrote."""


class FieldState(BaseModel):
    """``value`` is set only by a human act: an edit, or confirming the panel's draft."""

    value: Answer | None = None
    origin: Origin | None = None
    suggestion: Suggestion | None = None


class FieldUpdate(BaseModel):
    value: Answer | None = None
    confirmed: bool | None = None
    draft_sha: str | None = None
    """``text_sha`` of the panel draft the client showed. Confirming refuses a draft that
    changed since, so a confirmation never freezes text the reviewer did not read."""
    discard_suggestion: bool = False
    """Drop a suggestion the reviewer does not want. Not part of any answer."""


class FieldView(BaseModel):
    field_id: str
    question: str
    instructions: str
    kind: Literal["choice", "text", "confirm"]
    required: bool
    options: list[str]
    value: Answer | None
    origin: Origin | None
    confirmed: bool
    panel_value: Answer | None
    panel_spread: float | None
    panel_label: str | None
    citations: list[CitationView]
    suggestion: Suggestion | None
    revising: bool = False
    revise_error: str | None = None
    draft_sha: str | None = None
    """``text_sha`` of the panel draft shown, for the client to send back on confirming."""
    criterion_id: str | None = None
    """The rubric criterion a rating field asks for."""
    seats: dict[str, Answer] = {}
    """On a rating field, each seat's stance as one of the form's options."""


class Ruling(BaseModel):
    """The reviewer's call on one crux the panel left open. It is the human's, like a value."""

    side: Side
    note: str = ""
    at: str


class RulingUpdate(BaseModel):
    side: Side | None = None
    """None withdraws the ruling."""
    note: str = Field(default="", max_length=4_000)
    value: Answer | None = None
    """For a split score: the rating the ruling sets on the field that asks for that
    criterion, in the same write."""


class CheckUpdate(BaseModel):
    done: bool


class Approval(BaseModel):
    at: str
    digest: str
    """What was approved: the answers, rulings and ticked checks as they stood, hashed."""
    counts: dict[str, int] = {}


class ApprovalView(BaseModel):
    at: str
    current: bool
    """False once an answer, ruling or tick changed after the approval."""
    counts: dict[str, int] = {}


class ExportView(BaseModel):
    at: str
    snapshot: str
    """Short id of the exported answers and rulings, printed in the file and the document."""
    current: bool
    """False once an answer or ruling changed after the export: the file is stale."""


class FormBlockView(BaseModel):
    submission: str
    title: str | None


class WorksheetView(BaseModel):
    status: Status
    packet_key: str | None
    """The block of the venue's offline file this review fills; None until the file is known."""
    fields: list[FieldView]
    missing: list[str]
    blocks: list[FormBlockView] = []
    """Set when an uploaded file has several blocks and none could be matched to this job."""
    rulings: dict[str, Ruling] = {}
    """By crux id: ``criterion:<criterion_id>`` or ``claim:<event_id>``."""
    checked: list[str] = []
    """The verify-yourself items the reviewer marked as checked."""
    approval: ApprovalView | None = None
    export: ExportView | None = None
    cruxes: list[str] = []
    """What the panel left open, by crux id; a ruling settles one."""


class Panel(BaseModel):
    """The panel's position on one rating field."""

    value: Answer | None = None
    spread: float | None = None
    label: str | None = None
    seats: dict[str, Answer] = {}
    """Each seat's current stance as the form's option, by participant id."""


def answered(field: FormField, state: FieldState) -> bool:
    """True when the human's part of ``state`` answers ``field``."""
    if state.value is None:
        return False
    if field.kind == "confirm":
        return state.value is True
    return bool(str(state.value).strip())


def missing_fields(fields: Sequence[FormField], states: Mapping[str, FieldState]) -> list[str]:
    return [
        f.field_id
        for f in fields
        if f.required and not answered(f, states.get(f.field_id, FieldState()))
    ]


def status_of(missing: Sequence[str], exported: bool, *, signed_through: bool = False) -> Status:
    """``exported``: the venue file was written from the answers as they stand now.
    ``signed_through``: no venue form to fill and the review signed as it stands, which
    ``WorksheetStore.finished`` counts as through. The signed review is then the export."""
    if missing:
        return "draft"
    return "exported" if exported or signed_through else "ready"


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def suggestion_stale(state: FieldState, draft: str | None) -> bool:
    """A suggestion is stale once the field's text is not the one the writer rewrote:
    adopting it would drop the edit made in between."""
    found = state.suggestion
    if found is None or found.base_sha is None:
        return False
    current = str(state.value) if state.value is not None else draft
    return current is None or text_sha(current) != found.base_sha


def apply_update(
    field: FormField, state: FieldState, draft: str | None, update: FieldUpdate, *, sent: set[str]
) -> FieldState:
    """``state`` after one request. ``sent`` names the body's fields, so a null value clears."""
    next_state = state.model_copy()
    if update.discard_suggestion:
        next_state.suggestion = None
    if "value" in sent:
        found = next_state.suggestion
        if found is not None and update.value == found.text and suggestion_stale(state, draft):
            raise Conflict(f"{field.question!r} changed after you sent it back; send it again")
        return _set_value(field, next_state, update.value)
    if update.confirmed is True:
        if next_state.value is None:
            if not draft:
                raise ValidationFailed(f"{field.question!r} has no panel draft to confirm")
            if update.draft_sha is not None and update.draft_sha != text_sha(draft):
                raise Conflict(f"the panel's draft of {field.question!r} changed; read it again")
            next_state.value, next_state.origin = draft, "panel"
        return next_state
    if update.confirmed is False:
        if next_state.origin == "you":
            raise ValidationFailed(f"{field.question!r} is your own text; edit or clear it")
        next_state.value, next_state.origin = None, None
        return next_state
    if update.discard_suggestion:
        return next_state
    raise ValidationFailed("send a value, confirmed, or discard_suggestion")


def _set_value(field: FormField, state: FieldState, value: Answer | None) -> FieldState:
    if value is None:
        state.value, state.origin = None, None
        return state
    if field.kind == "choice":
        value = resolve_option(field.options, str(value))
    elif field.kind == "confirm":
        if not isinstance(value, bool):
            raise ValidationFailed(f"{field.question!r} takes true or false")
    elif not isinstance(value, str):
        raise ValidationFailed(f"{field.question!r} takes text")
    if state.suggestion is not None and value == state.suggestion.text:
        state.suggestion = None
    state.value, state.origin = value, "you"
    return state


def panel_position(
    field: FormField,
    *,
    decided: Answer | None,
    stances: Mapping[str, Any],
    ordered: bool,
) -> Panel:
    """The panel's median option and spread for a rating field: the lower median, as the
    kernel takes it. ``decided`` is the option the ledger decided, used when the stances
    do not place an ordered median. The spread is in scale units."""
    if field.kind != "choice" or field.source != "criterion":
        return Panel()
    at = {pid: i for pid, v in stances.items() if (i := _option_index(field, v)) is not None}
    seats: dict[str, Answer] = {pid: field.options[i] for pid, i in sorted(at.items())}
    picks = sorted(at.values(), key=lambda i: _rank(field, i))
    if ordered and picks:
        median = picks[(len(picks) - 1) // 2]
        option = field.options[median]
        return Panel(value=option, spread=_spread(field, picks), label=_short(option), seats=seats)
    if decided is None:
        return Panel(seats=seats)
    return Panel(value=decided, label=_short(str(decided)), seats=seats)


def _option_index(field: FormField, value: Any) -> int | None:
    for i, candidate in enumerate(field.values):
        if isinstance(value, bool) or isinstance(candidate, bool):
            if str(candidate).lower() == str(value).lower():
                return i
        elif isinstance(value, int | float) and isinstance(candidate, int | float):
            if float(candidate) == float(value):
                return i
        elif str(candidate).strip().casefold() == str(value).strip().casefold():
            return i
    return None


def _numeric(field: FormField) -> bool:
    return bool(field.values) and all(
        isinstance(v, int | float) and not isinstance(v, bool) for v in field.values
    )


def _rank(field: FormField, i: int) -> float:
    """Where option ``i`` sits on the scale: its value, which a form listing its best
    option first gives in descending order. Without numeric values, its place in the list."""
    value = field.values[i]
    return float(value) if _numeric(field) and isinstance(value, int | float) else float(i)


def _spread(field: FormField, picks: Sequence[int]) -> float:
    """``picks`` in scale order; the spread is in scale units."""
    return _rank(field, picks[-1]) - _rank(field, picks[0])


def _short(option: str) -> str:
    head = option.split(":", 1)[0].strip()
    return head or option


class StoredWorksheet(BaseModel):
    status: Status = "draft"
    states: dict[str, FieldState] = Field(default_factory=dict)
    form_text: str | None = None
    packet_key: str | None = None
    exported_at: str | None = None
    exported_digest: str | None = None
    """``export_digest`` of what the last export wrote; the export is current while it matches."""
    rulings: dict[str, Ruling] = Field(default_factory=dict)
    checked: dict[str, str] = Field(default_factory=dict)
    """Verify-yourself item ids the reviewer checked, with when."""
    approval: Approval | None = None
