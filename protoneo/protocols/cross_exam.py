"""``cross_exam``: the extremes of each crux examine each other (§7.2).

An exchange is two steps. In the ``cross_examine`` step the protocol pairs the
two extreme stance holders of each criterion crux, widest spread first, up to
``pairs_per_step`` pairs with no participant in two pairs. The examiner gets a
``cross_examine`` turn against the target's strongest valid claim. In the
following ``respond`` step every target with an open challenge or question
from that step answers it. When nothing is left to answer the respond step is
skipped.

Direction alternates between exchanges: in the first the low holder examines
the high holder, in the second the reverse, so both sides get examined.

The strongest claim is chosen from the target's valid claims, preferring those
the target's current stance on the criterion rests on, then trusted over
untrusted, then more citations, then the earliest. A target with no valid claim
is examined on the stance itself.

Stops: ``consensus`` when no criterion crux remains, ``completed`` (``max_steps``)
after ``max_steps`` exchanges, ``stalemate`` when the last step accepted no
turns or no crux has two respond-capable extremes.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from protoneo.ledger.cruxes import Crux
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEvent
from protoneo.protocols.base import AgendaItem, Protocol, Step, Stop, TurnKind, Visibility
from protoneo.protocols.state import RunState, StepSummary

__all__ = ["CROSS_INSTRUCTIONS", "CrossExam", "CrossExamParams", "strongest_claim"]

CROSS_INSTRUCTIONS = (
    "Cross-examine the event on your agenda. Challenge it or question it, cite the evidence "
    "for each objection, and address each challenge or question to the event's speaker."
)
ANSWER_INSTRUCTIONS = (
    "Answer each challenge and question on your agenda. Concede what the evidence does not "
    "support. Change a stance only when you can point to a new basis from another "
    "participant, and target that basis in the stance."
)

_ITEM_KINDS = frozenset({"challenge", "question"})


class CrossExamParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    pairs_per_step: int = Field(default=2, ge=1)
    max_steps: int = Field(default=3, ge=1)
    """Exchanges. Each exchange is a cross_examine step and, when needed, a respond step."""
    crux_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    visibility: Visibility = "anonymized"
    require_basis_for_change: bool = True


def strongest_claim(ledger: LedgerState, speaker: str, criterion_id: str) -> LedgerEvent | None:
    """The claim of ``speaker`` to examine on ``criterion_id`` (see the module doc)."""
    stance = ledger.current_stance(speaker, criterion_id)
    basis = set(stance.targets) if stance is not None else set()
    claims = [ev for ev in ledger.valid_claims() if ev.speaker == speaker]
    if not claims:
        return stance
    return min(
        claims,
        key=lambda ev: (
            ev.event_id not in basis,
            not ledger.is_trusted(ev.event_id),
            -len(ev.citations),
            ev.seq,
        ),
    )


def _kind_of(state: RunState, step: StepSummary) -> TurnKind | None:
    turns = state.step_turns(step)
    return turns[0].kind if turns else None


def _pairs(
    state: RunState, cruxes: list[Crux], responders: set[str], flip: bool, cap: int
) -> list[tuple[Crux, str, str]]:
    """``(crux, examiner, target)`` for the widest cruxes, each participant in one pair."""
    ranked = sorted(
        (c for c in cruxes if c.kind == "criterion" and len(c.extremes) == 2),
        key=lambda c: -c.spread,
    )
    used: set[str] = set()
    out: list[tuple[Crux, str, str]] = []
    for crux in ranked:
        low, high = crux.extremes
        examiner, target = (high, low) if flip else (low, high)
        if {examiner, target} & used or not {examiner, target} <= responders:
            continue
        used |= {examiner, target}
        out.append((crux, examiner, target))
        if len(out) == cap:
            break
    return out


def _answer_agendas(state: RunState, step: StepSummary) -> dict[str, list[AgendaItem]]:
    """Open challenges and questions from ``step`` per participant they concern."""
    ledger = state.ledger
    examiners = {t.participant_id for t in state.step_turns(step)}
    out: dict[str, list[AgendaItem]] = {}
    for ev in ledger.events:
        if ev.seq <= step.as_of_seq or ev.kind not in _ITEM_KINDS or ev.speaker not in examiners:
            continue
        if not ledger.is_open(ev.event_id):
            continue
        owners = set(ev.addressed_to)
        owners |= {ledger.event(t).speaker for t in ev.targets if t in ledger}
        for pid in sorted(owners - {ev.speaker}):
            out.setdefault(pid, []).append(AgendaItem(kind="event", ref=ev.event_id))
    return out


class CrossExam(Protocol):
    name = "cross_exam"
    Params = CrossExamParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, CrossExamParams)
        last = state.latest_step()
        if last is not None and state.accepted_count(last) == 0:
            return Stop(reason="stalemate", detail="no accepted turns")
        responders = {
            x.participant_id for x in state.spec.participants if "respond" in x.capabilities
        }
        if last is not None and _kind_of(state, last) is TurnKind.CROSS_EXAMINE:
            agendas = {k: v for k, v in _answer_agendas(state, last).items() if k in responders}
            if agendas:
                return self._answer_step(state, p, agendas)
        exchanges = sum(1 for s in state.steps if _kind_of(state, s) is TurnKind.CROSS_EXAMINE)
        if exchanges >= p.max_steps:
            return Stop(reason="completed", detail="max_steps")
        cruxes = [
            c for c in state.ledger.cruxes(state.spec.criteria, p.crux_threshold)
            if c.kind == "criterion"
        ]  # fmt: skip
        if not cruxes:
            return Stop(reason="consensus")
        pairs = _pairs(state, cruxes, responders, exchanges % 2 == 1, p.pairs_per_step)
        if not pairs:
            return Stop(reason="stalemate", detail="no crux has two respond-capable extremes")
        return self._cross_step(state, p, pairs, exchanges + 1)

    def _cross_step(
        self, state: RunState, p: CrossExamParams, pairs: list[tuple[Crux, str, str]], round: int
    ) -> Step:
        requests = []
        for crux, examiner, target in sorted(pairs, key=lambda x: x[1]):
            assert crux.criterion_id is not None
            agenda = [
                AgendaItem(
                    kind="criterion", ref=crux.criterion_id, note=f"crux spread={crux.spread:.2f}"
                )
            ]
            focus = strongest_claim(state.ledger, target, crux.criterion_id)
            if focus is not None:
                agenda.append(AgendaItem(kind="event", ref=focus.event_id, note="cross-examine"))
            requests.append(
                state.request(
                    self.name,
                    examiner,
                    TurnKind.CROSS_EXAMINE,
                    phase="cross_exam",
                    round=round,
                    visibility=p.visibility,
                    agenda=agenda,
                    instructions=CROSS_INSTRUCTIONS,
                )  # fmt: skip
            )
        return Step(requests=requests)

    def _answer_step(
        self, state: RunState, p: CrossExamParams, agendas: dict[str, list[AgendaItem]]
    ) -> Step:
        round = sum(1 for s in state.steps if _kind_of(state, s) is TurnKind.CROSS_EXAMINE)
        requests = [
            state.request(
                self.name,
                pid,
                TurnKind.RESPOND,
                phase="cross_exam",
                round=round,
                visibility=p.visibility,
                agenda=agendas[pid],
                instructions=ANSWER_INSTRUCTIONS,
                require_basis_for_change=p.require_basis_for_change,
            )  # fmt: skip
            for pid in sorted(agendas)
        ]
        return Step(requests=requests)
