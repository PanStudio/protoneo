"""The reviewer's own review as a document: their answers, question by question.

Only what the human owns is written. A field that still holds the panel's draft says so
and shows none of it, so the file never passes the panel's words off as the reviewer's.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from apps.review.worksheet.model import FieldView

__all__ = ["document_stem", "review_markdown"]


def _question(text: str) -> str:
    return re.sub(r"\s*\(required\)\s*$", "", text, flags=re.IGNORECASE).strip()


def _answer(f: FieldView, signed: bool) -> str:
    if not f.confirmed:
        # Signed, an optional question left open was the reviewer's choice, not a to-do.
        if signed:
            return "_Left unanswered._"
        if f.origin == "panel":
            return "_Not yours yet: the panel's draft is still on the worksheet._"
        return "_Not answered yet._"
    if isinstance(f.value, bool):
        return "Yes" if f.value else "No"
    text = str(f.value or "").strip()
    return text or "_Left blank._"


def review_markdown(
    title: str, fields: Sequence[FieldView], *, when: str,
    signed: str | None = None, current: bool = False, snapshot: str | None = None,
) -> str:  # fmt: skip
    """Markdown of the reviewer's answers to ``fields``, in form order.

    ``signed`` is when the reviewer signed, if they have; ``current`` says the answers
    are still the ones the signature covers. A file passed on says which it is.
    ``snapshot`` is the short id of these answers, which the venue file exported from
    the same answers prints too."""
    open_ = [_question(f.question) for f in fields if f.required and not f.confirmed]
    if signed and current:
        said = f"_Signed {signed}: the answers your signature covers._"
    elif signed:
        said = (f"_Your answers as of {when}. You signed {signed}, then changed the review;"
                " sign again to cover the changes._")  # fmt: skip
    else:
        said = f"_Your answers as of {when}._"
    out = [f"# Your review: {title}", "", said, ""]
    if snapshot:
        out += [f"_Review snapshot {snapshot}._", ""]
    if open_:
        n = len(open_)
        out += [f"> {n} required {'answer needs' if n == 1 else 'answers need'} you: "
                + "; ".join(open_) + ".", ""]  # fmt: skip
    for f in fields:
        out += [f"## {_question(f.question)}", "", _answer(f, bool(signed and current)), ""]
    return "\n".join(out).rstrip() + "\n"


def document_stem(title: str, fallback: str) -> str:
    """A file name stem from the paper's title, as the signed review names its file:
    lower case, hyphens, at most 60 characters and whole words."""
    stem = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if len(stem) > 60:
        cut = stem[:61]
        stem = cut[: cut.rfind("-")] if cut.rfind("-") > 0 else stem[:60]
    return f"{stem or fallback}-your-review"
