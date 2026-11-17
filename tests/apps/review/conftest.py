"""A synthetic adaptive_venue run shared by the review tests.

Ledger (visible to everyone):
e1 claim p_technical #weakness (verified), e2 stance p_technical overall_merit=2,
e3 claim p_skeptic #weakness (verified), e4 stance p_skeptic overall_merit=4,
e5 challenge p_novelty -> e1 to p_technical (verified, open),
e6 claim p_clarity #strength (verified), e7 question p_skeptic to p_technical (open).

overall_merit is a criterion crux (2 vs 4) and e1 is a claim crux (open e5).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from apps.review.policy import load_prompt
from apps.review.programs import Program, load_program
from protoneo.core.spec import Citation, ParticipantSpec, RunSpec
from protoneo.core.turns import TurnKind, TurnRequest
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.ledger.views import LedgerView, Visibility
from protoneo.llm.types import LLMRequest

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def spec_for(program: Program) -> RunSpec:
    """A RunSpec with one AI participant ``p_<role_id>`` per program role."""
    participants = [
        ParticipantSpec(
            participant_id=f"p_{r.role_id}", kind="ai", role=r.display_role,
            persona=load_prompt(r.persona_file), model="m/test", capabilities=r.capabilities,
        )
        for r in program.panel
    ]  # fmt: skip
    return RunSpec(
        app="review", criteria=program.criteria, participants=participants,
        protocol=program.protocol, policy="review",
    )  # fmt: skip


SPEC = spec_for(load_program("adaptive_venue"))


def _ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "not_applicable")
    return LedgerEvent(
        run_id="r1", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


def _cite(quote: str) -> list[Citation]:
    return [Citation(span_id="src_x:s:3", quote=quote, status="verified")]


LEDGER = [
    _ev(1, "claim", "p_technical", text="The headline gain has no variance reported.",
        tags=["weakness"], citations=_cite("a 2.1x gain"), verification="verified",
        ext={"review": {"kind": "clarity", "severity": "major"}}),
    _ev(2, "stance", "p_technical", criterion_id="overall_merit", value=2, confidence=0.7,
        text="Evaluation gaps."),
    _ev(3, "claim", "p_skeptic", text="Scale claims are not measured.", tags=["weakness"],
        citations=_cite("scales to any size"), verification="verified"),
    _ev(4, "stance", "p_skeptic", criterion_id="overall_merit", value=4, confidence=0.5,
        text="Useful idea."),
    _ev(5, "challenge", "p_novelty", "e1", addressed_to=["p_technical"],
        text="Table 2 reports three runs.", citations=_cite("three runs"),
        verification="verified"),
    _ev(6, "claim", "p_clarity", text="The design section is easy to follow.",
        tags=["strength"], citations=_cite("we describe the design"), verification="verified"),
    _ev(7, "question", "p_skeptic", addressed_to=["p_technical"], text="Which workload?"),
]  # fmt: skip
STATE = reduce(LEDGER)


def view_for(viewer: str, visibility: Visibility = "anonymized") -> LedgerView:
    return LedgerView.build(
        STATE, viewer_id=viewer, visibility=visibility, participants=SPEC.participants,
        seed=7,
    )  # fmt: skip


def request_for(kind: TurnKind, speaker: str, visibility: Visibility) -> TurnRequest:
    return TurnRequest(
        turn_id="t1", participant_id=speaker, kind=kind, phase=kind.value, round=0,
        visibility=visibility, as_of_seq=STATE.seq, protocol_path="sequence",
        require_basis_for_change=kind is TurnKind.RESPOND,
    )  # fmt: skip


@pytest.fixture
def spec() -> RunSpec:
    return SPEC


@pytest.fixture
def make_view() -> Callable[..., LedgerView]:
    return view_for


@pytest.fixture
def make_req() -> Callable[..., TurnRequest]:
    return request_for


@pytest.fixture
def build_spec() -> Callable[[Program], RunSpec]:
    return spec_for


# A synthetic lineup in the shape of a real one. Routes are fake; no gateway is contacted.
LINEUP_YAML = """
name: synthetic
thinking_off:
  reasoning_effort: none
  chat_template_kwargs: {enable_thinking: false}
nodes:
  dyn: {resident_models: 1, swap_s: 11}
  edge: {resident_models: 1}
  zb: {resident_models: 3}
models:
  fast:
    route: dyn/fast-model
    node: dyn
    family: fam_a
    context_window: 131072
    capabilities: {tools: true, json_schema: true, vision: true}
  mid:
    route: edge/mid-model
    node: edge
    family: fam_b
    context_window: 131072
    capabilities: {tools: true, json_schema: true}
  light:
    route: zb/light-model
    node: zb
    family: fam_c
    context_window: 131072
    capabilities: {tools: true, json_schema: true}
  big:
    route: dyn/big-model
    node: dyn
    family: fam_b
    context_window: 131072
    capabilities: {tools: true, json_schema: true, reasoning: true}
    thinking: {reasoning_effort: medium}
    max_tokens: 16384
roles:
  panel:
    technical: fast
    skeptic: fast
    novelty: mid
    clarity: light
    methodology: light
  synthesizer: big
  report_writer: big
  fast_structured: light
  vision: fast
  analysis: fast
phase_order: [panel, "swap:dyn->big", synthesize, report]
"""


@pytest.fixture
def lineup_home(tmp_path: Path) -> Path:
    """A PROTONEO_HOME holding ``lineups/synthetic.yaml``."""
    (tmp_path / "lineups").mkdir()
    (tmp_path / "lineups" / "synthetic.yaml").write_text(LINEUP_YAML, encoding="utf-8")
    return tmp_path


# A scripted panel for end-to-end runs on the synthetic paper. It reads the criteria
# and their values from the prompt, so it fits every program. On the first criterion
# technical scores the second level and skeptic the second-to-last (2 and 4 on a 1-5
# scale), so the debate has a crux to work on; other scores take the middle level.
_SPAN = re.compile(r"^⟦(s\d*:\d+)⟧ (.+)$", re.M)
_STANCE = re.compile(r"^(e\d+) \|[^|]*\| stance (\w+)=(-?\d+|True|False)\b", re.M)
_CLAIM = re.compile(r"^(e\d+) \|[^|]*\| claim\b", re.M)
_WEAK = re.compile(r"^(e\d+) \|[^\n]*#weakness[^\n]*#severity:(?:major|critical)", re.M)
_CRITERION = re.compile(r'^- "(\w+)" \(.*\) Values: (.+)\.$', re.M)
_CHAIR = re.compile(r"exactly one per chair criterion \(([^)]*)\)")
_CHAIR_ITEM = re.compile(r"^(e\d+) \| Chair\b", re.M)


_LEVEL = re.compile(r"(?:^|, )(-?\d+|[Tt]rue|[Ff]alse)(?= \(|, |$)")


def _levels(req: LLMRequest) -> dict[str, list[Any]]:
    """Each criterion's allowed values. Labels may hold commas, so a value is a number or
    boolean that starts the list or follows ", " and precedes its label or the next one."""
    return {
        cid: [v.lower() == "true" if v[0] in "TtFf" else int(v) for v in _LEVEL.findall(values)]
        for cid, values in _CRITERION.findall(_prompt(req))
    }


def _score(levels: list[Any], pid: str, first: bool) -> Any:
    if first and pid == "p_technical":
        return levels[1]
    if first and pid == "p_skeptic":
        return levels[-2]
    return levels[len(levels) // 2]


def _prompt(req: LLMRequest) -> str:
    return "\n".join(m.content for m in req.messages)


def _evidence(req: LLMRequest, pick: int) -> list[dict[str, str]]:
    spans = [(m, t) for m, t in _SPAN.findall(_prompt(req)) if len(t.split()) >= 12]
    marker, text = spans[pick % len(spans)]
    return [{"span": marker, "quote": " ".join(text.split()[:8])}]


def _assess(req: LLMRequest, pid: str) -> dict[str, Any]:
    scores = [
        {"criterion_id": c, "decisive_concern": "c1", "strongest_strength": "s1",
         "value": _score(levels, pid, i == 0), "confidence": 0.7, "reason": f"{c} as read"}
        for i, (c, levels) in enumerate(_levels(req).items())
    ]  # fmt: skip
    concern = {"text": f"{pid} finds the evaluation thin.", "kind": "unsupported",
               "claim": "the headline result", "severity": "major", "fixability": "easy",
               "remedy": "Report the variance.", "section": "Evaluation",
               "evidence": _evidence(req, 3)}  # fmt: skip
    return {
        "summary": "A client-side checkpoint aggregation layer.",
        "strengths": [{"text": "The design is clear.", "evidence": _evidence(req, 1)}],
        "concerns": [concern], "questions": [], "scores": scores,
    }  # fmt: skip


def _synthesize(req: LLMRequest) -> dict[str, Any]:
    by_crit: dict[str, list[tuple[str, str]]] = {}
    for event_id, crit, value in _STANCE.findall(_prompt(req)):
        by_crit.setdefault(crit, []).append((event_id, value))
    # Real synthesizers name the claims behind a split, which is what puts it on the page.
    claims = _CLAIM.findall(_prompt(req))[:2]
    cruxes = [
        {"text": f"The panel disagrees on {crit}.", "events": [e for e, _ in found] + claims,
         "status": "unresolved", "resolution": ""}
        for crit, found in by_crit.items()
        if len({v for _, v in found}) > 1
    ]  # fmt: skip
    first = next(iter(by_crit.values()))[0][0]
    out: dict[str, Any] = {
        "summary": "Useful design, thin evaluation.",
        "agreements": [{"text": "The design is clear.", "events": [first]}],
        "cruxes": cruxes,
        "dispositions": [
            {"events": weak, "disposition": "uncertain", "note": "Still open."}
        ] if (weak := _WEAK.findall(_prompt(req))) else [],
        "revision_plan": [{"priority": 1, "action": "Report variance.", "events": [first]}],
    }
    chair = _CHAIR.search(_prompt(req))
    if chair:
        levels = _levels(req)
        out["decisions"] = [
            {"criterion_id": cid, "value": levels[cid][len(levels[cid]) // 2],
             "reason": "The rubric stances centre here.", "events": [first]}
            for cid in re.findall(r'"(\w+)"', chair.group(1))
        ]  # fmt: skip
    return out


_QUESTION = re.compile(r"^(\w+): (.+)\noptions:\n((?:  - .*\n?)+)(\(give \w+)?", re.M)
_TEXT = re.compile(r"^(\w+): (.+)\n\(a text question", re.M)
_HUMAN_WORDS = ("expertise", "confidence", "email", "copy")


def import_mapping(req: LLMRequest) -> dict[str, Any]:
    """A form mapping for any Linklings form: the panel answers every choice question
    except the reviewer's own, each quoting the span that holds the question's title."""
    text = _prompt(req)
    spans = _SPAN.findall(text)
    out: dict[str, Any] = {}
    for key, title, options, unranked in _QUESTION.findall(text):
        human = any(w in title.lower() for w in _HUMAN_WORDS)
        head = title.split("(")[0].strip()
        found = next(((sid, body) for sid, body in spans if head in body), None)
        cites = [{"span": found[0], "quote": head}] if found and not human else []
        item: dict[str, Any] = {
            "answered_by": "human" if human else "panel", "description": title,
            "citations": cites,
        }  # fmt: skip
        if unranked == "(give scale":
            count = len([o for o in options.splitlines() if o.strip()])
            item |= {"scale": "ordinal", "ranks": list(range(1, count + 1))}
        elif unranked == "(give better":
            item["better"] = "higher_numbers"
        out[key] = item
    for key, title in _TEXT.findall(text):
        human = any(w in title.lower() for w in _HUMAN_WORDS)
        out[key] = {"answered_by": "human" if human else "panel"}
    return out


def clerk_events(req: LLMRequest) -> dict[str, Any]:
    """The clerk's events for a human's free-text answer: one claim quoting the transcript."""
    found = _SPAN.search(_prompt(req))
    assert found, "the clerk prompt shows no transcript span"
    marker, text = found.groups()
    claim = {
        "local_id": "c1", "kind": "claim", "targets": [], "addressed_to": [],
        "criterion_id": None, "text": text.strip(), "value": None, "confidence": None,
        "tags": [], "ext": {"outcome": None},
        "citations": [{"span_id": marker, "event_id": None, "quote": " ".join(text.split()[:6])}],
    }  # fmt: skip
    return {"events": [claim]}


def _chair_answers(req: LLMRequest) -> list[dict[str, Any]]:
    """A panelist answers every open item the chair addressed to them."""
    section = _prompt(req).split("ITEMS ADDRESSED TO YOU", 1)[-1]
    return [
        {"type": "answer", "targets": [event_id], "addressed_to": [], "polarity": None,
         "text": "As the source states, on the chair's item.", "evidence": _evidence(req, 4)}
        for event_id in _CHAIR_ITEM.findall(section)
    ]  # fmt: skip


def _ask_chair(req: LLMRequest, pid: str) -> list[dict[str, Any]]:
    """The skeptic asks a seated chair one thing in the first debate round."""
    prompt = _prompt(req)
    if pid != "p_skeptic" or "A human chair oversees" not in prompt or "round 1." not in prompt:
        return []
    return [{"type": "question", "targets": [], "addressed_to": ["Chair"], "polarity": None,
             "text": "Is the workload in this passage the one the program cares about?",
             "evidence": _evidence(req, 6)}]  # fmt: skip


def _anchors(req: LLMRequest) -> list[list[dict[str, str]]]:
    """One evidence list per span of the source shown, skipping the shortest spans."""
    spans = [(m, t) for m, t in _SPAN.findall(_prompt(req)) if len(t.split()) >= 6]
    return [[{"span": m, "quote": " ".join(t.split()[:6])}] for m, t in spans]


def _analysis_nodes(req: LLMRequest, entries: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
    anchors = _anchors(req)
    return [
        {"id": local, "type": kind, "label": label, "detail": "",
         "evidence": anchors[i % len(anchors)]}
        for i, (local, kind, label) in enumerate(entries)
    ] if anchors else []  # fmt: skip


def analysis_claims(req: LLMRequest) -> dict[str, Any]:
    """A claims map whose every quote is text the prompt shows, so it verifies."""
    nodes = _analysis_nodes(req, [
        ("c1", "contribution", "The main contribution"), ("c2", "claim", "The headline claim"),
        ("c3", "limitation", "A stated limitation"), ("c4", "assumption", "A stated assumption"),
    ])  # fmt: skip
    edges = [
        {"source": "c1", "target": "c2", "type": "supports"},
        {"source": "c3", "target": "c2", "type": "limits"},
        {"source": "c2", "target": "c4", "type": "assumes"},
    ]
    return {"nodes": nodes, "edges": edges if nodes else []}


_KNOWN_CLAIM = re.compile(r"^(n\d+) \| claim \| ", re.M)


def analysis_graph(req: LLMRequest) -> dict[str, Any]:
    """Methods and evaluation linked among themselves and to the first claim listed."""
    nodes = _analysis_nodes(req, [
        ("m1", "method", "The method"), ("w1", "workload", "The workload"),
        ("k1", "metric", "The metric"), ("b1", "baseline", "The baseline"),
        ("r1", "result", "The result"),
    ])  # fmt: skip
    edges = [
        {"source": "m1", "target": "w1", "type": "evaluated_on"},
        {"source": "r1", "target": "k1", "type": "measured_by"},
        {"source": "m1", "target": "b1", "type": "compared_to"},
        {"source": "m1", "target": "r1", "type": "produces"},
    ]
    claim = _KNOWN_CLAIM.search(_prompt(req))
    if claim:
        edges.append({"source": "r1", "target": claim.group(1), "type": "supports"})
    return {"nodes": nodes, "edges": edges if nodes else []}


def review_respond(req: LLMRequest) -> dict[str, Any] | str:
    if req.tags["kind"] == "source_figure":
        return "Scripted figure: a line chart with two rising series."
    if req.tags["kind"] == "source_equation":
        return "x = y + 1"
    if req.tags["kind"] == "analysis_claims":
        return analysis_claims(req)
    if req.tags["kind"] == "analysis_graph":
        return analysis_graph(req)
    if req.tags["kind"] == "program_import":
        return import_mapping(req)
    if req.tags["kind"] == "clerk":
        return clerk_events(req)
    kind, pid = req.tags["kind"], req.tags["participant_id"]
    if kind == "assess":
        return _assess(req, pid)
    if kind == "respond":
        action = {"type": "claim", "targets": [], "addressed_to": [], "polarity": "weakness",
                  "text": "The scaling claim rests on simulation only.",
                  "evidence": _evidence(req, 5)}  # fmt: skip
        return {"actions": [*_chair_answers(req), *_ask_chair(req, pid), action],
                "score_updates": []}  # fmt: skip
    if kind == "synthesize":
        return _synthesize(req)
    if kind == "interview":
        ev = _evidence(req, 2)[0]
        answer = {
            "local_id": "a1", "kind": "answer", "targets": [], "addressed_to": [],
            "criterion_id": None, "text": "The evaluation is thin, as quoted.", "value": None,
            "confidence": None, "tags": [], "ext": {"outcome": None},
            "citations": [{"span_id": ev["span"], "event_id": None, "quote": ev["quote"]}],
        }  # fmt: skip
        return {"events": [answer]}
    cites = [e | {"event": None} for e in _evidence(req, 2)]
    section = {"body_md": "The panel was split on overall merit.", "citations": cites}
    ids = re.findall(r'^Section "([^"]+)", titled', req.messages[-1].content, re.M)
    return {"sections": dict.fromkeys(ids, section)} if ids else section


@pytest.fixture
def review_responder() -> Callable[[LLMRequest], dict[str, Any] | str]:
    return review_respond
