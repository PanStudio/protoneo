"""ReviewPolicy: the review contracts from v0.2, rebuilt on the ledger (architecture §23.1).

``assess`` turns become a summary note, claims tagged ``strength`` or
``weakness`` (weaknesses carry ``ext.review``), questions and one stance per
criterion. ``respond`` turns become ledger actions plus basis-backed stance
updates, replacing the v0.2 "six delta" objects. ``synthesize`` turns become
one synthesis note citing ledger events, plus chair decisions when a criterion
uses ``decision_rule: chair``. Other turn kinds fall back to GenericPolicy.

``interpret`` raises ``ContractViolation`` only for contract problems. The
kernel's ``validate_drafts`` runs afterwards and owns references, scales and
the stance basis rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from apps.review.policy import contracts as c
from protoneo.sdk import (
    Citation,
    ContractViolation,
    Criterion,
    GenericPolicy,
    LedgerEventDraft,
    LedgerView,
    OutputContract,
    ParticipantSpec,
    Policy,
    RunSpec,
    TurnKind,
    TurnRequest,
)

__all__ = [
    "MAX_QUOTE_CHARS",
    "PROMPTS_DIR",
    "ReviewPolicy",
    "load_prompt",
    "prompt_exists",
    "venue_rules",
    "compliance_rules",
]

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
# The prompt asks for short quotes; the hard bound is the kernel Citation limit, because a
# long verbatim quote still verifies mechanically and rejecting it wastes whole attempts.
MAX_QUOTE_CHARS = 600
DEFAULT_CRUX_THRESHOLD = 0.25

LEGACY_DELTA_KEYS = frozenset(
    {
        "stance_change", "strongest_agreement", "strongest_disagreement", "evidence_correction",
        "include_in_final_review", "exclude_from_final_review", "new_strengths",
        "new_weaknesses", "resolved_weaknesses", "score_changes", "agreements", "disagreements",
    }
)  # fmt: skip
_ADDRESSED_KINDS = frozenset({"challenge", "correction"})
REJECT_CASE = "reject_case"


def load_prompt(name: str) -> str:
    """The text of the prompt template ``name``, such as ``technical.md``."""
    return (PROMPTS_DIR / name).read_text(encoding="utf-8").strip()


def prompt_exists(name: str) -> bool:
    path = (PROMPTS_DIR / name).resolve()
    return path.parent == PROMPTS_DIR and path.is_file()


class ReviewPolicy(Policy):
    name = "review"
    version = "1"
    strictness = "flag"

    def __init__(self) -> None:
        self._shared = load_prompt("shared.md")
        self._fallback = GenericPolicy()

    def system_rules(self, participant: ParticipantSpec, spec: RunSpec) -> str:
        venue = spec.policy_params.get("venue")
        compliance = spec.policy_params.get("compliance")
        rules = self._shared + panel_rules(spec.participants)
        rules += venue_rules(venue) if isinstance(venue, dict) else ""
        return rules + compliance_rules(compliance) if isinstance(compliance, dict) else rules

    def contract(
        self, req: TurnRequest, participant: ParticipantSpec, spec: RunSpec
    ) -> OutputContract:
        if req.kind is TurnKind.ASSESS:
            scored = c.scored_criteria(spec, participant.participant_id)
            schema, text = c.assess_schema(scored), c.assess_instructions(scored, participant.role)
        elif req.kind is TurnKind.RESPOND:
            scored = c.scored_criteria(spec, participant.participant_id)
            concede = c.concedable(req.agenda)
            schema = c.respond_schema(scored, concede)
            text = c.respond_instructions(scored, concede)
        elif req.kind is TurnKind.SYNTHESIZE:
            schema, text = c.synthesize_schema(spec), c.synthesize_instructions(spec)
        else:
            return self._fallback.contract(req, participant, spec)
        return OutputContract(schema=schema, instructions=text)

    def interpret(
        self, req: TurnRequest, output: dict[str, Any], view: LedgerView, spec: RunSpec
    ) -> list[LedgerEventDraft]:
        if req.kind is TurnKind.ASSESS:
            scored = c.scored_criteria(spec, req.participant_id)
            _check_schema(c.assess_schema(scored), output)
            return _interpret_assess(output, scored)
        if req.kind is TurnKind.RESPOND:
            _reject_legacy_delta(output)
            # The flat schema gives clear messages; the concession check adds what the
            # turn's response_format enforces with an enum of concedable events.
            _check_schema(c.respond_schema(c.scored_criteria(spec, req.participant_id)), output)
            _check_concessions(output["actions"], c.concedable(req.agenda))
            return _interpret_respond(output, view, spec)
        if req.kind is TurnKind.SYNTHESIZE:
            _check_schema(c.synthesize_schema(spec), output)
            return _interpret_synthesize(output, view, spec)
        return self._fallback.interpret(req, output, view, spec)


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


# Shared checks


def _check_schema(schema: dict[str, Any], output: dict[str, Any]) -> None:
    errors = sorted(
        Draft202012Validator(schema).iter_errors(output), key=lambda e: list(e.absolute_path)
    )
    if errors:
        raise ContractViolation(
            [f"output{_path(list(e.absolute_path))}: {e.message}" for e in errors]
        )


def _path(parts: list[int | str]) -> str:
    return "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in parts)


def _reject_legacy_delta(output: dict[str, Any]) -> None:
    legacy = sorted(LEGACY_DELTA_KEYS & output.keys())
    if legacy:
        raise ContractViolation(
            [
                f"output uses the retired delta fields {legacy}. Answer with "
                '{"actions": [...], "score_updates": [...]} instead: put agreements in '
                '"support" actions, disagreements in "challenge" or "correction" actions '
                "that target event IDs, and score changes in score_updates with a basis "
                "of other panelists' event IDs"
            ]
        )


def _citations(items: list[dict[str, str]], where: str, problems: list[str]) -> list[Citation]:
    out: list[Citation] = []
    for i, ev in enumerate(items):
        span, quote = ev["span"].strip(), " ".join(ev["quote"].split())
        loc = f"{where}.evidence[{i}]"
        if not span:
            problems.append(f"{loc}.span is empty; use the marker before the quote, such as 's:12'")
        if not quote:
            problems.append(f"{loc}.quote is empty; copy the exact words from the span")
        elif len(quote) > MAX_QUOTE_CHARS:
            problems.append(
                f"{loc}.quote has {len(quote)} characters; quote at most {MAX_QUOTE_CHARS}"
            )
        else:
            out.append(Citation(span_id=span, quote=quote))
    return out


def _confidence(value: float, where: str, problems: list[str]) -> float | None:
    if 0.0 <= value <= 1.0:
        return value
    problems.append(f"{where}.confidence {value} must be between 0 and 1")
    return None


def _nonempty(text: str, where: str, problems: list[str]) -> str:
    stripped = text.strip()
    if not stripped:
        problems.append(f"{where}.text is empty")
    return stripped


def _raise(problems: list[str]) -> None:
    if problems:
        raise ContractViolation(problems)


def _check_concessions(actions: list[dict[str, Any]], concede: list[str]) -> None:
    problems = []
    for i, a in enumerate(actions):
        if a["type"] != "concession":
            continue
        wrong = [t for t in a["targets"] if t not in concede]
        if not concede:
            problems.append(
                f"actions[{i}] is a concession, but no open challenge or correction targets "
                "your claims this turn. Use support to agree with another panelist's claim"
            )
        elif wrong or not a["targets"]:
            problems.append(
                f"actions[{i}] concedes {wrong or 'nothing'}; a concession may target only "
                f"{concede}, the open challenges and corrections of your own claims. Use "
                "support to agree with another panelist's claim"
            )
    _raise(problems)


# assess


def _interpret_assess(
    output: dict[str, Any], scored: Sequence[Criterion]
) -> list[LedgerEventDraft]:
    problems: list[str] = []
    summary = output["summary"].strip()
    if not summary:
        problems.append("output.summary is empty; summarize what the work claims")
    drafts = [LedgerEventDraft(local_id="n1", kind="note", text=summary, tags=["summary"])]
    drafts.append(_reject_case(output["strongest_reason_to_reject"], problems))
    for i, item in enumerate(output["strengths"], start=1):
        where = f"strengths[{i - 1}]"
        drafts.append(
            LedgerEventDraft(
                local_id=f"s{i}", kind="claim", tags=["strength"],
                text=_nonempty(item["text"], where, problems),
                citations=_citations(item["evidence"], where, problems),
            )
        )  # fmt: skip
    for i, item in enumerate(output["weaknesses"], start=1):
        where = f"weaknesses[{i - 1}]"
        review = {
            "severity": item["severity"],
            "fixability": item["fixability"],
            "target_section": item["section"].strip(),
        }
        drafts.append(
            LedgerEventDraft(
                local_id=f"w{i}", kind="claim", tags=["weakness"], ext={"review": review},
                text=_nonempty(item["text"], where, problems),
                citations=_citations(item["evidence"], where, problems),
            )
        )  # fmt: skip
    for i, item in enumerate(output["questions"], start=1):
        text = _nonempty(item["text"], f"questions[{i - 1}]", problems)
        drafts.append(LedgerEventDraft(local_id=f"q{i}", kind="question", text=text))
    drafts += _assess_stances(output, scored, problems)
    _raise(problems)
    return drafts


def _reject_case(item: dict[str, Any], problems: list[str]) -> LedgerEventDraft:
    where = "strongest_reason_to_reject"
    citations = _citations(item["evidence"], where, problems)
    if not citations:
        problems.append(f"{where}.evidence is empty; quote the text the case rests on")
    review = {"severity": item["severity"], "fixability": item["fixability"]}
    return LedgerEventDraft(
        local_id="r1", kind="claim", tags=["weakness", REJECT_CASE], ext={"review": review},
        text=_nonempty(item["text"], where, problems), citations=citations,
    )  # fmt: skip


def _assess_stances(
    output: dict[str, Any], scored: Sequence[Criterion], problems: list[str]
) -> list[LedgerEventDraft]:
    scores = output["scores"]
    wanted = [cr.criterion_id for cr in scored]
    given = [s["criterion_id"] for s in scores]
    missing = [cid for cid in wanted if cid not in given]
    repeated = sorted({cid for cid in given if given.count(cid) > 1})
    if missing:
        problems.append(f"output.scores is missing criteria {missing}; score each exactly once")
    if repeated:
        problems.append(f"output.scores repeats criteria {repeated}; score each exactly once")
    rated = [output["strongest_reason_to_reject"], *output["weaknesses"]]
    ids = ["r1", *(f"w{i}" for i in range(1, len(output["weaknesses"]) + 1))]
    weak = {i: (w["severity"], w["fixability"]) for i, w in zip(ids, rated, strict=True)}
    strong = [f"s{i}" for i in range(1, len(output["strengths"]) + 1)]
    by_id = {cr.criterion_id: cr for cr in scored}
    stances = []
    for i, given in enumerate(scores, start=1):
        where, s = f"scores[{i - 1}]", dict(given)
        basis = _score_basis(s, by_id.get(s["criterion_id"]), weak, strong, where, problems)
        stances.append(_stance(f"v{i}", s, where, problems, targets=basis))
    return stances


def _score_basis(
    s: dict[str, Any],
    criterion: Criterion | None,
    weak: dict[str, tuple[str, str]],
    strong: list[str],
    where: str,
    problems: list[str],
) -> list[str]:
    """The decisive weakness and strongest strength an assess score rests on, as targets.

    A graded score below the top of its scale must name the weakness that keeps it from
    the level above, so every score points at the evidence that sets it. On a capped
    criterion a score above the bottom must also name the strength that keeps it from the
    level below, and a score over the cap its decisive weakness sets (``contracts.ceiling``)
    is lowered to the cap in ``s``, which keeps the score it gave under ``capped_from``."""
    refs: dict[str, str | None] = {}
    for field, allowed in (("decisive_weakness", list(weak)), ("strongest_strength", strong)):
        ref = (s.get(field) or "").strip().lower() or None
        if ref is not None and ref not in allowed:
            problems.append(
                f"{where}.{field} {ref!r} is not one of your events; use one of {allowed}"
            )
            ref = None
        refs[field] = ref
    if criterion is not None and c.graded(criterion) and criterion.scale.contains(s["value"]):
        position = criterion.scale.normalize(s["value"])
        if position < 1 and s.get("decisive_weakness") in (None, ""):
            # The contract asks for a weakness about this criterion, so a model whose
            # weaknesses are all about other criteria needs the way to add one; the
            # list alone left local seats repeating the same score three times.
            title = criterion.title
            problems.append(
                f"{where} scores {s['value']!r}, below the top of the scale, but names no "
                f"decisive_weakness for {title!r}. Name the weakness about {title!r} that "
                f"keeps it from the level above: one of ({', '.join(weak)}) if it is about "
                f"{title!r}; if none is, add a weakness about {title!r} to weaknesses and "
                f"name it (w{len(weak)})"
            )
        decisive = refs["decisive_weakness"]
        if decisive is not None:
            severity, fixability = weak[decisive]
            cap = c.ceiling(criterion, severity, fixability)
            if cap is not None and position > criterion.scale.normalize(cap) + 1e-9:
                s["capped_from"], s["value"] = s["value"], cap
                s["cap_note"] = (
                    f"Lowered from {s['capped_from']!r} to {cap!r}: {decisive} is {severity} "
                    f"and {fixability} to fix."
                )
        if c.capped(criterion) and position > 0 and s.get("strongest_strength") in (None, ""):
            fix = f"({', '.join(strong)})" if strong else "(you listed no strengths)"
            problems.append(
                f"{where} scores {s['value']!r}, above the bottom of the scale, but names no "
                f"strongest_strength; name the strength that keeps it from the level below "
                f"{fix}"
            )
    return [r for r in refs.values() if r is not None]


def _stance(
    local_id: str, s: dict[str, Any], where: str, problems: list[str], *, targets: list[str]
) -> LedgerEventDraft:
    reason = s["reason"].strip()
    if not reason:
        problems.append(f"{where}.reason is empty; explain the score")
    ext = {"review": {"capped_from": s["capped_from"]}} if "capped_from" in s else {}
    text = f"{reason} {s['cap_note']}" if "cap_note" in s else reason
    return LedgerEventDraft(
        local_id=local_id, kind="stance", criterion_id=s["criterion_id"], value=s["value"],
        confidence=_confidence(s["confidence"], where, problems), text=text, targets=targets,
        ext=ext,
    )  # fmt: skip


# respond


def _interpret_respond(
    output: dict[str, Any], view: LedgerView, spec: RunSpec
) -> list[LedgerEventDraft]:
    problems: list[str] = []
    actions, updates = output["actions"], output["score_updates"]
    if not actions and not updates:
        problems.append("output has no actions and no score_updates; answer your agenda items")
    drafts = [_action(i, a, view, problems) for i, a in enumerate(actions)]
    given = [u["criterion_id"] for u in updates]
    repeated = sorted({cid for cid in given if given.count(cid) > 1})
    if repeated:
        problems.append(f"output.score_updates repeats criteria {repeated}; update each once")
    drafts += [
        _stance(f"u{i}", u, f"score_updates[{i - 1}]", problems, targets=list(u["basis"]))
        for i, u in enumerate(updates, start=1)
    ]
    _raise(problems)
    return drafts


def _action(
    index: int, a: dict[str, Any], view: LedgerView, problems: list[str]
) -> LedgerEventDraft:
    where = f"actions[{index}]"
    kind = a["type"]
    tags = [a["polarity"]] if kind == "claim" and a["polarity"] else []
    addressed = list(a["addressed_to"]) or (
        _target_speakers(a["targets"], view) if kind in _ADDRESSED_KINDS else []
    )
    return LedgerEventDraft(
        local_id=f"a{index + 1}", kind=kind, targets=list(a["targets"]), addressed_to=addressed,
        text=_nonempty(a["text"], where, problems), tags=tags,
        citations=_citations(a["evidence"], where, problems),
    )  # fmt: skip


def _target_speakers(targets: list[str], view: LedgerView) -> list[str]:
    """Labels of the other speakers of visible targets, so a challenge reaches its addressee."""
    labels: list[str] = []
    for t in targets:
        if not view.is_visible(t):
            continue
        speaker = view.event(t).speaker
        if speaker != view.viewer_id and speaker != "system":
            label = view.label_for(speaker)
            if label not in labels:
                labels.append(label)
    return labels


# synthesize


def _interpret_synthesize(
    output: dict[str, Any], view: LedgerView, spec: RunSpec
) -> list[LedgerEventDraft]:
    problems: list[str] = []
    summary = output["summary"].strip()
    if not summary:
        problems.append("output.summary is empty; state the contribution and main concerns")
    for field in ("agreements", "cruxes", "revision_plan"):
        for i, item in enumerate(output[field]):
            if not item["events"]:
                problems.append(f"output.{field}[{i}].events is empty; cite ledger event IDs")
    for i, crux in enumerate(output["cruxes"]):
        if crux["status"] == "resolved" and not crux["resolution"].strip():
            problems.append(f"output.cruxes[{i}] is resolved but has no resolution text")
    problems += _uncovered_cruxes(output["cruxes"], view, spec)
    referenced = _referenced_events(output)
    synthesis = {k: output[k] for k in ("agreements", "cruxes", "revision_plan")}
    drafts = [
        LedgerEventDraft(
            local_id="syn1", kind="note", text=summary, tags=["synthesis"],
            citations=[Citation(event_id=e) for e in referenced], ext={"synthesis": synthesis},
        )
    ]  # fmt: skip
    drafts += _chair_decisions(output.get("decisions", []), spec, problems)
    _raise(problems)
    return drafts


def _referenced_events(output: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for field in ("agreements", "cruxes", "revision_plan", "decisions"):
        for item in output.get(field, []):
            seen += [e for e in item["events"] if e not in seen]
    return seen


def _uncovered_cruxes(cruxes: list[dict[str, Any]], view: LedgerView, spec: RunSpec) -> list[str]:
    """Rule 8: every crux the ledger still holds must appear as an unresolved crux."""
    unresolved = [set(x["events"]) for x in cruxes if x["status"] == "unresolved"]
    problems: list[str] = []
    for crux in view.state.cruxes(spec.criteria, _crux_threshold(spec)):
        if crux.kind == "claim" and crux.event_id and view.is_visible(crux.event_id):
            anchors = {crux.event_id, *crux.open_items}
            what = f"claim {crux.event_id} has open challenges {crux.open_items}"
        elif crux.kind == "criterion" and crux.criterion_id:
            anchors = {
                e.event_id for e in view.events
                if e.kind == "stance" and e.criterion_id == crux.criterion_id
            }  # fmt: skip
            what = f"current scores on {crux.criterion_id!r} still differ"
        else:
            continue
        if not any(anchors & events for events in unresolved):
            problems.append(
                f"the ledger still disputes this: {what}. List it in cruxes with status "
                f"'unresolved' and cite at least one of {sorted(anchors, key=_seq)}"
            )
    return problems


def _seq(event_id: str) -> int:
    return int(event_id[1:]) if event_id[1:].isdigit() else 0


def _crux_threshold(spec: RunSpec) -> float:
    """The debate's crux threshold, so synthesis and debate agree on what is disputed."""
    stack: list[dict[str, Any]] = [spec.protocol.model_dump()]
    while stack:
        node = stack.pop()
        params = node.get("params", {})
        if node.get("name") == "moderated_debate" and "crux_threshold" in params:
            return float(params["crux_threshold"])
        stack += params.get("phases", [])
    return DEFAULT_CRUX_THRESHOLD


def _chair_decisions(
    decisions: list[dict[str, Any]], spec: RunSpec, problems: list[str]
) -> list[LedgerEventDraft]:
    wanted = [cr.criterion_id for cr in c.chair_criteria(spec)]
    given = [d["criterion_id"] for d in decisions]
    if sorted(given) != sorted(wanted):
        problems.append(f"output.decisions must hold exactly one decision for each of {wanted}")
    return [
        LedgerEventDraft(
            local_id=f"d{i}", kind="decision", criterion_id=d["criterion_id"], value=d["value"],
            text=d["reason"].strip(), targets=list(d["events"]), ext={"method": "chair"},
        )
        for i, d in enumerate(decisions, start=1)
    ]  # fmt: skip
