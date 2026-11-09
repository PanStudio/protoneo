"""``moderated_debate``: ask only the participants who have something to answer (§7.2).

Each step builds an agenda per participant from the ledger:

- every open challenge, question or correction addressed to them,
- every criterion crux where they hold one of the two extreme stances,
- every claim they spoke that has an open challenge or correction against it.

A criterion crux leaves a participant's agenda once they have argued it: when
they had an accepted turn in a debate step that started after the last stance
movement on that criterion, the values they argued against still stand, and
asking again only yields a restated stance. Any stance change on the criterion
puts it back on the agenda of its extremes.

Participants with the ``respond`` capability and a non-empty agenda each get a
``respond`` turn. The debate stops on consensus (no cruxes and no open items),
on stalemate (``patience`` consecutive debate steps without progress, or no
agenda left), or after ``max_steps`` debate steps. A step makes progress when
it changes a stance value, concedes or retracts, or disputes an event nobody
had disputed before. Restated stances, further challenges of an already
disputed event and challenges of a challenge or correction do not count, because
they continue a dispute rather than move it.

Two stops are softened so a ``sequence`` still reaches its later phases. When
the debate reaches ``max_steps`` it returns ``Stop("completed", "max_steps")``,
because running out of rounds is a normal end of a debate rather than a
failure. When the previous debate step accepted no turns it returns
``Stop("stalemate", "no accepted turns")``, because retrying the same agenda
would fail the same way and synthesis can still work from the ledger. Budget
stops belong to the runtime, which checks usage between steps.

With ``params.moderator`` set, a ``moderate`` step precedes each respond step
and the moderator's ``note.ext.agenda`` replaces the rule-based agenda when it
is valid (see ``moderator``). Stop checks and step counts then cover only the
respond steps.

A chair can scope the debate: a chair's note tagged ``chair_scope`` replaces the
rule-based agenda with the chair's own items until they are answered.

A chair's open item outranks those stops. When a stop would otherwise end the
debate and a chair's challenge or question is still open for a panelist, one more
step runs with only those panelists and only those items, up to ``max_chair_steps``
past ``max_steps``. Recomputing the stop in ``sequence`` means this works after the
debate has already handed over: the chair's question reopens it.
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field

from protoneo.ledger.cruxes import Crux
from protoneo.ledger.state import LedgerState
from protoneo.protocols.base import AgendaItem, Protocol, Step, Stop, TurnKind, Visibility
from protoneo.protocols.moderator import moderate_request, read_agenda, resolve_moderator
from protoneo.protocols.state import RunState, StepSummary

__all__ = [
    "CHAIR_NOTE",
    "CHAIR_SCOPE",
    "DEBATE_INSTRUCTIONS",
    "ModeratedDebate",
    "ModeratedDebateParams",
    "debate_agendas",
]

DEBATE_INSTRUCTIONS = (
    "Address each agenda item. Answer the challenges and questions addressed to you. "
    "Challenge claims you dispute and cite the evidence for your objection. "
    "Change a stance only when you can point to a new basis from another participant, "
    "and target that basis in the stance."
)

CHAIR_NOTE = (
    "A human chair oversees this debate. Answer the Chair's items like any other, with "
    "evidence. Address a question to the Chair only when the source cannot settle it."
)

CHAIR_SCOPE = "chair_scope"
_DISPUTE_KINDS = frozenset({"challenge", "correction"})
_RESOLVE_KINDS = frozenset({"concession", "retract"})


class ModeratedDebateParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_steps: int = Field(default=4, ge=1)
    crux_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    patience: int = Field(default=1, ge=1)
    max_speakers: int | None = Field(default=None, ge=1)
    """Speakers per step. ``None`` lets every respond-capable participant with an agenda speak."""
    visibility: Visibility = "anonymized"
    require_basis_for_change: bool = True
    moderator: str | None = None
    """A participant with the ``moderate`` capability who sets each round's agenda."""
    max_chair_steps: int = Field(default=3, ge=0)
    """Steps past ``max_steps`` that a chair's open items may still call."""


def debate_agendas(
    ledger: LedgerState,
    cruxes: list[Crux],
    participant_ids: list[str],
    argued: Callable[[str, str], bool] | None = None,
) -> dict[str, list[AgendaItem]]:
    """The non-empty agenda of each participant in ``participant_ids``, keyed in their order.

    ``argued(pid, criterion_id)`` says whether ``pid`` already argued that criterion crux
    since its last stance movement; such cruxes stay off ``pid``'s agenda.
    """
    out: dict[str, list[AgendaItem]] = {}
    for pid in participant_ids:
        agenda = [AgendaItem(kind="event", ref=ev.event_id) for ev in ledger.open_items(pid)]
        for crux in cruxes:
            if crux.kind == "criterion" and crux.criterion_id and pid in crux.extremes:
                if argued is not None and argued(pid, crux.criterion_id):
                    continue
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


def _last_moves(ledger: LedgerState) -> dict[str, int]:
    """Per criterion, the seq of the latest stance that was a speaker's first or a new value."""
    moves: dict[str, int] = {}
    last: dict[tuple[str, str], object] = {}
    for ev in ledger.events:
        if ev.kind != "stance" or ev.criterion_id is None:
            continue
        key = (ev.speaker, ev.criterion_id)
        if key not in last or last[key] != ev.value:
            moves[ev.criterion_id] = ev.seq
        last[key] = ev.value
    return moves


def _argued(state: RunState) -> Callable[[str, str], bool]:
    """Whether a participant had an accepted debate turn after the criterion last moved."""
    moves = _last_moves(state.ledger)
    spoke: dict[str, int] = {}
    for step in state.steps:
        for turn in state.step_turns(step):
            if turn.status == "accepted":
                spoke[turn.participant_id] = step.as_of_seq
    return lambda pid, cid: spoke.get(pid, -1) >= moves.get(cid, 0)


def _chairs(state: RunState) -> set[str]:
    """The human chairs: humans who moderate, and who answer outside the debate."""
    return {
        p.participant_id
        for p in state.spec.participants
        if p.kind == "human" and "moderate" in p.capabilities
    }


def _has_open_items(state: RunState) -> bool:
    """Open items someone in the debate can answer."""
    chairs = _chairs(state)
    return any(
        state.ledger.open_items(p.participant_id)
        for p in state.spec.participants
        if p.participant_id not in chairs
    )


def _chair_scoped(state: RunState) -> bool:
    """Whether a chair has limited the debate to the items they put to the panel."""
    chairs = _chairs(state)
    return any(
        ev.kind == "note" and ev.speaker in chairs and CHAIR_SCOPE in ev.tags
        and state.ledger.is_valid(ev.event_id)
        for ev in state.ledger.events
    )  # fmt: skip


def _chair_agendas(state: RunState, responders: list[str]) -> dict[str, list[AgendaItem]]:
    """Per panelist, the open items a chair put to them."""
    chairs = _chairs(state)
    out: dict[str, list[AgendaItem]] = {}
    for pid in responders:
        items = [
            AgendaItem(kind="event", ref=ev.event_id, note="from the chair")
            for ev in state.ledger.open_items(pid)
            if ev.speaker in chairs
        ]
        if items:
            out[pid] = items
    return out


def _step_made_progress(ledger: LedgerState, after: int, upto: int) -> bool:
    """Whether events with ``after < seq <= upto`` moved the debate (see the module doc)."""
    disputed: set[str] = set()
    for ev in ledger.events:
        if ev.seq > upto:
            break
        if ev.seq > after:
            if ev.kind in _RESOLVE_KINDS:
                return True
            if ev.kind in _DISPUTE_KINDS and not set(ev.targets) <= disputed:
                return True
            if ev.kind == "stance" and ev.criterion_id is not None:
                earlier = [
                    s for s in ledger.stance_history(ev.speaker, ev.criterion_id) if s.seq < ev.seq
                ]
                if not earlier or earlier[-1].value != ev.value:
                    return True
        if ev.kind in _DISPUTE_KINDS:
            disputed.update([*ev.targets, ev.event_id])  # a counter-challenge continues its dispute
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


def _instructions(state: RunState) -> str:
    if _chairs(state):
        return f"{DEBATE_INSTRUCTIONS} {CHAIR_NOTE}"
    return DEBATE_INSTRUCTIONS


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


def _only(state: RunState, kind: TurnKind) -> RunState:
    """``state`` restricted to steps whose turns are of ``kind``; the step index stays global."""
    steps = [s for s in state.steps if any(t.kind is kind for t in state.step_turns(s))]
    kept = {t for s in steps for t in s.turn_ids}
    turns = {k: v for k, v in state.turns.items() if k in kept}
    return state.model_copy(update={"steps": steps, "turns": turns})


class ModeratedDebate(Protocol):
    name = "moderated_debate"
    Params = ModeratedDebateParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, ModeratedDebateParams)
        if p.moderator is None:
            return self._round(state, p)
        moderator = resolve_moderator(state, p.moderator)
        last = state.latest_step()
        if last is None or not any(t.kind is TurnKind.MODERATE for t in state.step_turns(last)):
            return self._round(state, p, moderator=moderator)
        debate = _only(state, TurnKind.RESPOND)
        cruxes = state.ledger.cruxes(state.spec.criteria, p.crux_threshold)
        speakers, agendas = self._rule_agendas(debate, p, cruxes)
        reading = read_agenda(state, moderator, last, set(self._responders(state)), p.max_speakers)
        if reading.agendas is not None:
            return self._respond(debate, p, sorted(reading.agendas), reading.agendas,
                                 reading.rationale)  # fmt: skip
        rationale = f"{reading.rationale}; fell back to the rule-based agenda"
        return self._respond(debate, p, speakers, agendas, rationale)

    @staticmethod
    def _responders(state: RunState) -> list[str]:
        return [x.participant_id for x in state.spec.participants if "respond" in x.capabilities]

    def _rule_agendas(
        self, state: RunState, p: ModeratedDebateParams, cruxes: list[Crux]
    ) -> tuple[list[str], dict[str, list[AgendaItem]]]:
        agendas = debate_agendas(state.ledger, cruxes, self._responders(state), _argued(state))
        return _select_speakers(state, agendas, p.max_speakers), agendas

    def _stop(
        self, state: RunState, debate: RunState, p: ModeratedDebateParams, cruxes: list[Crux],
        speakers: list[str],
    ) -> Stop | None:  # fmt: skip
        """Why the debate ends now, if it does."""
        last = debate.latest_step()
        if last is not None and debate.accepted_count(last) == 0:
            return Stop(reason="stalemate", detail="no accepted turns")
        if len(debate.steps) >= p.max_steps:
            return Stop(reason="completed", detail="max_steps")
        if _stalled_steps(debate) >= p.patience:
            return Stop(
                reason="stalemate",
                detail=f"no stance change or new dispute for {p.patience} step(s)",
            )
        if speakers:
            return None
        if debate_agendas(state.ledger, cruxes, self._responders(state)):
            return Stop(reason="stalemate", detail="every crux argued without a stance change")
        return Stop(reason="stalemate", detail="no respond-capable participant has an agenda")

    def _chair_step(
        self, state: RunState, debate: RunState, p: ModeratedDebateParams
    ) -> Step | None:
        """The step that answers a chair's open items, when any remain and the bound allows.

        A step that accepted nothing is not retried for items it already saw, because the
        same request would fail the same way.
        """
        if len(debate.steps) >= p.max_steps + p.max_chair_steps:
            return None
        agendas = _chair_agendas(state, self._responders(state))
        last = debate.latest_step()
        if last is not None and debate.accepted_count(last) == 0:
            fresh = {i.ref for items in agendas.values() for i in items
                     if state.ledger.event(i.ref).seq > last.as_of_seq}  # fmt: skip
            if not fresh:
                return None
        if not agendas:
            return None
        return self._respond(debate, p, sorted(agendas), agendas, "the chair's open items")

    def _round(
        self, state: RunState, p: ModeratedDebateParams, *, moderator: str | None = None
    ) -> Step | Stop:
        """Stop checks over the debate steps, then a respond step or a moderate step."""
        debate = state if moderator is None else _only(state, TurnKind.RESPOND)
        if _chair_scoped(state):
            return self._chair_step(state, debate, p) or Stop(reason="completed", detail="chair")
        cruxes = state.ledger.cruxes(state.spec.criteria, p.crux_threshold)
        if not cruxes and not _has_open_items(state):
            return Stop(reason="consensus")
        speakers, agendas = self._rule_agendas(debate, p, cruxes)
        stop = self._stop(state, debate, p, cruxes, speakers)
        if stop is not None:
            return self._chair_step(state, debate, p) or stop
        if moderator is not None:
            proposals = {pid: agendas[pid] for pid in speakers}
            request = moderate_request(
                state, self.name, moderator, proposals, round=len(debate.steps) + 1
            )
            return Step(requests=[request])
        return self._respond(debate, p, speakers, agendas, "")

    def _respond(
        self,
        debate: RunState,
        p: ModeratedDebateParams,
        speakers: list[str],
        agendas: dict[str, list[AgendaItem]],
        rationale: str,
    ) -> Step:
        requests = [
            debate.request(
                self.name,
                pid,
                TurnKind.RESPOND,
                phase="debate",
                round=len(debate.steps) + 1,
                visibility=p.visibility,
                agenda=agendas[pid],
                instructions=_instructions(debate),
                require_basis_for_change=p.require_basis_for_change,
                rationale=rationale,
            )
            for pid in speakers
        ]
        return Step(requests=requests)
