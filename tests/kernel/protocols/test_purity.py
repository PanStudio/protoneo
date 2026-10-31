"""Protocol scheduling is a pure function of RunState (invariant I-5)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest import mock

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from protoneo.core.clock import use_clock
from protoneo.core.spec import ProtocolSpec, RunSpec
from protoneo.ledger.reducer import reduce
from protoneo.ledger.types import LedgerEvent
from protoneo.protocols.base import Step, Stop
from protoneo.protocols.registry import default_registry
from protoneo.protocols.state import RunState, StepSummary, TurnSummary

T0 = datetime(2026, 1, 1, tzinfo=UTC)
STATUSES = ["accepted", "failed", "cancelled", "skipped"]


def _p(name: str, **params: Any) -> dict[str, Any]:
    return {"name": name, "params": params}


PROTOCOLS = [
    _p("independent"),
    _p("independent", quorum=1),
    _p("vote"),
    _p("synthesize"),
    _p("delphi"),
    _p("cross_exam"),
    _p("adversarial", rounds=2),
    _p("moderated_debate", moderator="m"),
    _p("sequence", phases=[_p("independent"), _p("synthesize")]),
    _p("sequence", phases=[_p("independent", quorum=1), _p("vote"), _p("synthesize")]),
    _p("sequence", phases=[_p("sequence", phases=[_p("independent")]), _p("synthesize")]),
]


def _spec(n_assessors: int, protocol: dict[str, Any], seed: int) -> RunSpec:
    panel: list[dict[str, Any]] = [
        {
            "participant_id": f"p{i}", "kind": "human", "role": "r",
            "capabilities": ["assess", "respond"], "tags": {"advocate": "xy"[i % 2]},
        }
        for i in range(n_assessors)
    ]  # fmt: skip
    for pid, cap in (("s", "synthesize"), ("j", "adjudicate"), ("m", "moderate")):
        panel.append({"participant_id": pid, "kind": "human", "role": "r", "capabilities": [cap]})
    crit = {
        "criterion_id": "c1",
        "title": "C",
        "scale": {"kind": "boolean"},
        "decision_rule": "majority",
    }
    return RunSpec.model_validate(
        {
            "app": "t",
            "policy": "p",
            "participants": panel,
            "criteria": [crit],
            "protocol": protocol,
            "seed": seed,
        }
    )


def _ledger(n: int) -> Any:
    return reduce(
        LedgerEvent(
            run_id="r",
            seq=i,
            event_id=f"e{i}",
            local_id="n",
            kind="note",
            speaker="s",
            verification="not_applicable",
            created_at=T0,
        )
        for i in range(1, n + 1)
    )


def _build(spec: RunSpec, history: list[tuple[Step, list[str], int]]) -> RunState:
    """Rebuild a RunState from scratch, as the runtime does from store rows."""
    turns: dict[str, TurnSummary] = {}
    steps: list[StepSummary] = []
    for index, (step, statuses, seq) in enumerate(history):
        for req, status in zip(step.requests, statuses, strict=True):
            turns[req.turn_id] = TurnSummary(
                turn_id=req.turn_id,
                participant_id=req.participant_id,
                kind=req.kind,
                phase=req.phase,
                round=req.round,
                step_index=index,
                status=status,  # type: ignore[arg-type]
            )
        steps.append(
            StepSummary(
                step_index=index,
                protocol_path=step.protocol_path,
                as_of_seq=seq,
                status="completed",
                turn_ids=[r.turn_id for r in step.requests],
            )
        )
    seq = history[-1][2] if history else 0
    return RunState(run_id="r", spec=spec, ledger=_ledger(seq), turns=turns, steps=steps)


def _no_clock() -> datetime:
    raise AssertionError("a protocol read the clock")


@settings(max_examples=60, deadline=None)
@given(
    data=st.data(),
    n_assessors=st.integers(1, 4),
    protocol=st.sampled_from(PROTOCOLS),
    seed=st.integers(0, 2**31),
)
def test_next_is_pure(
    data: st.DataObject, n_assessors: int, protocol: dict[str, Any], seed: int
) -> None:
    assume(protocol["name"] != "adversarial" or n_assessors >= 2)
    spec = _spec(n_assessors, protocol, seed)
    registry = default_registry()
    proto, params = registry.build(ProtocolSpec.model_validate(protocol))
    history: list[tuple[Step, list[str], int]] = []
    seen: set[str] = set()
    for _ in range(10):
        first, second = _build(spec, history), _build(spec, history)
        assert first == second
        with use_clock(_no_clock), mock.patch("builtins.open", side_effect=AssertionError):
            result = proto.next(first, params)
            again = proto.next(second, params)
            assert proto.next(first, params) == result
        assert result == again
        assert first.rng("x").random() == second.rng("x").random()
        if isinstance(result, Stop):
            return
        ids = {r.turn_id for r in result.requests}
        assert not ids & seen, "a turn ID was scheduled twice"
        seen |= ids
        statuses = [data.draw(st.sampled_from(STATUSES)) for _ in result.requests]
        seq = data.draw(st.integers(0, 3)) + (history[-1][2] if history else 0)
        history.append((result, statuses, seq))
    raise AssertionError("protocol did not stop within 10 steps")
