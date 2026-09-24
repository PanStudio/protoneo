"""``moderated_debate``: ask only the participants who have something to answer (§7.2).

Each step builds an agenda per participant from the ledger:

- every open challenge, question or correction addressed to them,
- every criterion crux where they hold one of the two extreme stances,
- every claim they spoke that has an open challenge or correction against it.

Participants with the ``respond`` capability and a non-empty agenda each get a
``respond`` turn. The debate stops on consensus (no cruxes and no open items),
on stalemate (``patience`` consecutive debate steps with no stance change and
no new challenge or correction), or after ``max_steps`` debate steps.

Two stops are softened so a ``sequence`` still reaches its later phases. When
the debate reaches ``max_steps`` it returns ``Stop("completed", "max_steps")``,
because running out of rounds is a normal end of a debate rather than a
failure. When the previous debate step accepted no turns it returns
``Stop("stalemate", "no accepted turns")``, because retrying the same agenda
would fail the same way and synthesis can still work from the ledger. Budget
stops belong to the runtime, which checks usage between steps.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from protoneo.ledger.cruxes import Crux
from protoneo.ledger.state import LedgerState
from protoneo.protocols.base import AgendaItem, Protocol, Step, Stop, TurnKind, Visibility
from protoneo.protocols.state import RunState, StepSummary

__all__ = ["DEBATE_INSTRUCTIONS", "ModeratedDebate", "ModeratedDebateParams", "debate_agendas"]

DEBATE_INSTRUCTIONS = (
    "Address each agenda item. Answer the challenges and questions addressed to you. "
    "Challenge claims you dispute and cite the evidence for your objection. "
    "Change a stance only when you can point to a new basis from another participant, "
    "and target that basis in the stance."
)

_PROGRESS_KINDS = frozenset({"challenge", "correction"})


class ModeratedDebateParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_steps: int = Field(default=4, ge=1)
    crux_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    patience: int = Field(default=1, ge=1)
    max_speakers: int | None = Field(default=None, ge=1)
    """Speakers per step. ``None`` lets every respond-capable participant with an agenda speak."""
    visibility: Visibility = "anonymized"
    require_basis_for_change: bool = True


def debate_agendas(
    ledger: LedgerState, cruxes: list[Crux], participant_ids: list[str]
) -> dict[str, list[AgendaItem]]:
    """The non-empty agenda of each participant in ``participant_ids``, keyed in their order."""
    out: dict[str, list[AgendaItem]] = {}
    for pid in participant_ids:
        agenda = [AgendaItem(kind="event", ref=ev.event_id) for ev in ledger.open_items(pid)]
        for crux in cruxes:
            if crux.kind == "criterion" and crux.criterion_id and pid in crux.extremes:
                agenda.append(
                    AgendaItem(
                        kind="criterion",
                        ref=crux.criterion_id,
                        note=f"crux spread={crux.spread:.2f}",
                    )
                )
            elif crux.kind == "claim" and crux.event_id:
                if ledger.event(crux.event_id).speaker == pid:
                    agenda.append(
                        AgendaItem(
                            kind="event",
                            ref=crux.event_id,
                            note="disputed by " + ", ".join(crux.open_items),
                        )
                    )
        if agenda:
            out[pid] = agenda
    return out


def _has_open_items(state: RunState) -> bool:
    return any(state.ledger.open_items(p.participant_id) for p in state.spec.participants)


def _step_made_progress(ledger: LedgerState, after: int, upto: int) -> bool:
    """Whether events with ``after < seq <= upto`` changed a stance or added a dispute."""
    for ev in ledger.events:
        if ev.seq <= after:
            continue
        if ev.seq > upto:
            break
        if ev.kind in _PROGRESS_KINDS:
            return True
        if ev.kind == "stance" and ev.criterion_id is not None:
            earlier = [
                s for s in ledger.stance_history(ev.speaker, ev.criterion_id) if s.seq < ev.seq
            ]
            if not earlier or earlier[-1].value != ev.value:
                return True
    return False


def _stalled_steps(state: RunState) -> int:
    """Consecutive most recent debate steps whose events show no progress."""
    steps: list[StepSummary] = state.steps
    if not steps:
        return 0
    bounds = [s.as_of_seq for s in steps[1:]] + [state.ledger.seq]
    stalled = 0
    for step, upto in zip(reversed(steps), reversed(bounds), strict=True):
        if _step_made_progress(state.ledger, step.as_of_seq, upto):
            break
        stalled += 1
    return stalled


def _select_speakers(
    state: RunState, agendas: dict[str, list[AgendaItem]], cap: int | None
) -> list[str]:
    """Speakers in participant ID order, capped to those with the longest agendas.

    Ties at the cap are broken by a shuffle seeded from the run, so the choice
    is deterministic for a given seed and step.
    """
    pids = sorted(agendas)
    if cap is None or cap >= len(pids):
        return pids
    order = list(pids)
    state.rng("moderated_debate:speakers").shuffle(order)
    order.sort(key=lambda p: -len(agendas[p]))
    return sorted(order[:cap])


class ModeratedDebate(Protocol):
    name = "moderated_debate"
    Params = ModeratedDebateParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, ModeratedDebateParams)
        cruxes = state.ledger.cruxes(state.spec.criteria, p.crux_threshold)
        if not cruxes and not _has_open_items(state):
            return Stop(reason="consensus")
        last = state.latest_step()
        if last is not None and state.accepted_count(last) == 0:
            return Stop(reason="stalemate", detail="no accepted turns")
        if len(state.steps) >= p.max_steps:
            return Stop(reason="completed", detail="max_steps")
        if _stalled_steps(state) >= p.patience:
            return Stop(
                reason="stalemate",
                detail=f"no stance change or new dispute for {p.patience} step(s)",
            )
        responders = [
            x.participant_id for x in state.spec.participants if "respond" in x.capabilities
        ]
        agendas = debate_agendas(state.ledger, cruxes, responders)
        speakers = _select_speakers(state, agendas, p.max_speakers)
        if not speakers:
            return Stop(reason="stalemate", detail="no respond-capable participant has an agenda")
        requests = [
            state.request(
                self.name,
                pid,
                TurnKind.RESPOND,
                phase="debate",
                round=len(state.steps) + 1,
                visibility=p.visibility,
                agenda=agendas[pid],
                instructions=DEBATE_INSTRUCTIONS,
                require_basis_for_change=p.require_basis_for_change,
            )
            for pid in speakers
        ]
        return Step(requests=requests)
