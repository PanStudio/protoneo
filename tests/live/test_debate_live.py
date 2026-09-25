"""Live: debate respond turns of the clarity panelist against the gateway (M2 follow-up).

The M1 runs lost whole debate turns because the clarity model kept emitting
``concession`` against other panelists' claims, which the kernel's own-event
rule rejects. The respond contract now offers ``concession`` only against the
open challenges of the speaker's own claims, through the response_format enum.

Two synthetic ledgers, scheduled by the real ``moderated_debate``: one where
another panelist challenges a claim of the clarity panelist (a concession is
available and correct) and one where it is not (no concession is offered).
Every attempt of every turn must be free of concession violations. The summary
line reports first-attempt acceptance.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from typing import Any

import pytest

from apps.review.casting import cast_from_lineup
from apps.review.policy import ReviewPolicy
from apps.review.programs import load_program
from protoneo.core.errors import NotFound
from protoneo.core.spec import Citation, RunSpec, Span
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.participants.executor import TurnContext, TurnExecutor
from protoneo.protocols.base import Step
from protoneo.protocols.moderated_debate import ModeratedDebate, ModeratedDebateParams
from protoneo.protocols.state import RunState
from protoneo.tools.registry import ToolRegistry

REPEATS = 2
T0 = datetime(2026, 1, 1, tzinfo=UTC)
SPEAKER = "p_clarity"
TEXTS = [
    "# Tiercache: a two-tier write buffer",
    "Tiercache buffers writes in node-local memory and drains them to a shared file system.",
    "The drain policy moves the oldest buffered blocks first when memory is 80 percent full.",
    "Section 5 describes the design in three figures with one paragraph each.",
    "Each experiment ran once; we report the single measured throughput for every setup.",
    "Tiercache reaches 2.1 times the write throughput of direct writes on eight nodes.",
]
SPANS = [
    Span(source_id="src_live", span_id=f"src_live:{i:05d}", seq=i, kind="text", text=t)
    for i, t in enumerate(TEXTS)
]


def _cite(seq: int, quote: str) -> list[Citation]:
    return [Citation(span_id=SPANS[seq].span_id, quote=quote, status="verified")]


def _ev(seq: int, kind: str, speaker: str, *targets: str, **kw: Any) -> LedgerEvent:
    kw.setdefault("verification", "verified" if kw.get("citations") else "not_applicable")
    return LedgerEvent(
        run_id="run_live", seq=seq, event_id=f"e{seq}", local_id=f"l{seq}", kind=kind,
        speaker=speaker, targets=list(targets), created_at=T0, **kw,
    )  # fmt: skip


def _stances(first: int, speaker: str, values: dict[str, int]) -> list[LedgerEvent]:
    return [
        _ev(first + i, "stance", speaker, criterion_id=cid, value=v, confidence=0.7, text="r")
        for i, (cid, v) in enumerate(values.items())
    ]


def _ledger(challenged: bool) -> list[LedgerEvent]:
    events = [
        _ev(1, "claim", SPEAKER, tags=["strength"],
            text="The evaluation reports the variance across repeated runs.",
            citations=_cite(4, "we report the single measured throughput")),
        *_stances(2, SPEAKER, {"overall_merit": 4, "soundness": 4, "novelty": 3,
                               "presentation": 4}),
        _ev(6, "claim", "p_skeptic", tags=["weakness"], text="Every result comes from a single "
            "run, so no variance is reported.", citations=_cite(4, "Each experiment ran once")),
        *_stances(7, "p_skeptic", {"overall_merit": 2, "soundness": 2, "novelty": 3,
                                   "presentation": 3}),
    ]  # fmt: skip
    if challenged:
        events.append(
            _ev(11, "challenge", "p_skeptic", "e1", addressed_to=[SPEAKER],
                text="The source says each experiment ran once, so there is no variance.",
                citations=_cite(4, "Each experiment ran once"))
        )  # fmt: skip
    return events


def _lineup() -> Lineup:
    try:
        return Lineup.load()
    except NotFound as exc:
        pytest.skip(str(exc))


async def _turns(challenged: bool, lineup: Lineup, llm: LiteLLMGateway) -> list[dict[str, Any]]:
    program = load_program("adaptive_venue")
    spec = RunSpec(
        app="review", criteria=program.criteria, participants=cast_from_lineup(program, lineup),
        protocol={"name": "moderated_debate"}, policy="review", sources=["src_live"], seed=7,
    )  # fmt: skip
    state = RunState(run_id="run_live", spec=spec, ledger=reduce(_ledger(challenged)))
    step = ModeratedDebate().next(state, ModeratedDebateParams())
    assert isinstance(step, Step), step
    [req] = [r for r in step.requests if r.participant_id == SPEAKER]
    participant = next(p for p in spec.participants if p.participant_id == SPEAKER)
    ctx = TurnContext(
        run_id="run_live", spec=spec, participant=participant, ledger=state.ledger, spans=SPANS,
        store=None, policy=ReviewPolicy(), tools=ToolRegistry(),
    )  # fmt: skip
    rows = []
    for k in range(REPEATS):
        started = time.monotonic()
        outcome = await TurnExecutor(llm).execute(
            req.model_copy(update={"turn_id": f"{req.turn_id}-{k}"}), ctx
        )
        verdicts = [e for e in json.loads(outcome.transcript) if e.get("type") == "attempt"]
        actions = [a["type"] for a in (outcome.output or {}).get("actions", [])]
        rows.append(
            {
                "challenged": challenged, "model": participant.model, "status": outcome.status,
                "attempts": outcome.attempts, "seconds": round(time.monotonic() - started, 1),
                "first_ok": bool(verdicts) and verdicts[0]["verdict"] == "accepted",
                "concession_violations": sum(
                    "(concession)" in v or "is a concession" in v or "concedes" in v
                    for e in verdicts for v in e.get("violations") or []
                ),
                "violations": [e.get("violations") for e in verdicts], "actions": actions,
                "conceded": [
                    t for e in outcome.events if e.kind == "concession" for t in e.targets
                ],
            }
        )  # fmt: skip
    return rows


async def test_clarity_respond_turns_make_no_invalid_concessions() -> None:
    lineup = _lineup()
    base_url, api_key = lineup.endpoint()
    llm = LiteLLMGateway.for_openai_compatible(base_url, api_key, model_info=lineup.model_infos())
    rows = await _turns(True, lineup, llm) + await _turns(False, lineup, llm)
    for row in rows:
        print(json.dumps(row))
    first = sum(r["first_ok"] for r in rows)
    print(f"first-attempt acceptance {first}/{len(rows)} on {rows[0]['model']}")
    assert all(r["concession_violations"] == 0 for r in rows)
    assert any(r["status"] == "accepted" for r in rows)
    assert all(set(r["conceded"]) <= {"e11"} for r in rows if r["challenged"])
