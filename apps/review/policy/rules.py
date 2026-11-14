"""The panel rules ReviewPolicy renders from the run, not the turn: the panel's seats and
remits, the venue the program targets, and the intake compliance result."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from protoneo.sdk import ParticipantSpec

__all__ = ["compliance_rules", "panel_rules", "venue_rules"]


def panel_rules(participants: Sequence[ParticipantSpec]) -> str:
    """The panel's assessing seats, so each seat spends its points on its own remit. The text
    is the same for every seat, so the cached prompt prefix holds across the panel."""
    seats = [p.role for p in participants if "assess" in p.capabilities]
    if len(seats) < 2:
        return ""
    return (
        "\n\n# This panel\n"
        "The panel has these assessing seats, each with its own remit:\n"
        + "\n".join(f"- {s}" for s in seats)
        + "\n\nAn assessing seat spends its strengths and weaknesses on its own remit. Each "
        "other seat raises the points of its remit, so add a point from outside yours only "
        "when your remit gives you evidence that seat would not see. The same point from "
        "several seats adds no weight to the synthesis. Still score every criterion your "
        "turn asks for."
    )


def venue_rules(venue: dict[str, Any]) -> str:
    """The venue section of the panel rules: what the call for papers asks the PC to assess."""
    parts = [f"\n\n# Venue: {venue.get('name', 'the target venue')}"]
    rate = venue.get("accept_rate")
    if isinstance(rate, int | float):
        parts.append(
            f"{venue.get('name', 'This venue')} accepts about {round(rate * 100)}% of its "
            "submissions, so most of the work it receives falls below its bar. Neither an "
            "accept score nor the borderline middle is a default: score each paper from its own "
            "decisive weakness and strongest strength, so that papers that differ get different "
            "scores. Give an accept score only to work whose strongest strength survives the "
            "strongest reason to reject it, and the top score only to work you would champion. "
            "Give a reject score when the decisive weakness cannot be fixed in a revision, "
            "however sound the rest of the work is."
        )
    sections = (
        ("The program committee assesses every submission on these aspects. Assess each "
         "of them, and say where the source leaves one unaddressed:", "assessment_aspects"),
        ("The call for papers lists these topics. Judge relevance and venue fit against them:",
         "topics"),
        ("The call for papers sets these submission rules. Flag a violation you can see in "
         "the source as a weakness:", "submission_rules"),
    )  # fmt: skip
    for lead, key in sections:
        items = [str(i) for i in venue.get(key) or []]
        if items:
            parts.append(lead + "\n" + "\n".join(f"- {i}" for i in items))
    return "\n\n".join(parts)


_SHOWN_FINDINGS = 5


_LEADS = frozenset({"consistency"})
"""Checks whose warnings the panel sees in full: leads to weigh, not settled facts."""
_HIDDEN = frozenset({"ai_writing"})
"""Checks a stored result may still carry from before they left compliance; the panel never
sees them. Whether a model wrote the prose is the human reader's hint, not a review input."""


def compliance_rules(compliance: dict[str, Any]) -> str:
    """The intake compliance result, so the panel takes page counts and anonymity as given
    and confirms the integrity leads against the source."""
    lines = [
        "\n\n# Intake compliance",
        "Deterministic checks ran on the submission before this review. The chair receives "
        "them beside your review. Take them as given: do not recount pages, re-check "
        "anonymity or re-audit the reference list, and do not raise or lower a criterion "
        "because of them.",
    ]
    names = set()
    for check in compliance.get("checks") or []:
        name = check.get("check")
        if name in _HIDDEN:
            continue
        names.add(name)
        lines.append(f"- {name}: {check.get('status')}. {check.get('detail')}")
        if check.get("status") != "fail" and not (name in _LEADS and check.get("status") == "warn"):
            continue
        findings = check.get("findings") or []
        for f in findings[:_SHOWN_FINDINGS]:
            where = f" (span {f['span_id']})" if f.get("span_id") else ""
            quote = f': "{str(f.get("quote"))[:120]}"' if f.get("quote") else ""
            lines.append(f"  - {f.get('note')}{where}{quote}")
        more = len(findings) - _SHOWN_FINDINGS + int(check.get("omitted") or 0)
        if more > 0:
            lines.append(f"  - and {more} more")
    if "consistency" in names:
        lines.append(
            "The consistency check lists numbers the paper states differently in different "
            "places. Each is a lead: read both spans. When they report the same quantity with "
            "different values, raise a weakness that cites both; when they are different "
            "quantities, ignore the lead. A tool named at two versions is a lead too: when "
            "a baseline ran an older release than the paper uses elsewhere, raise a weakness "
            "that cites both and asks for the comparison at one release."
        )
    return "\n".join(lines)
