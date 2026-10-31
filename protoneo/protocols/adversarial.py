"""``adversarial``: advocates argue assigned positions, an adjudicator rules then decides (§7.2).

Advocates are participants with the ``respond`` capability and a
``tags["advocate"]`` naming the position they argue. At least two distinct
positions are required. Positions take turns in sorted order: each argue step
gives every advocate of one position a ``respond`` turn, and ``rounds`` rounds
give every position ``rounds`` steps.

Then the adjudicator, a participant with the ``adjudicate`` capability, gets
two ``adjudicate`` turns in separate steps. The ``rule`` step lists every crux
(disputed claims and criteria) and asks for one ruling each; it is skipped when
nothing is disputed. The ``decide`` step lists the criteria and asks for the
decisions. Separate steps make ruling-then-decision an ordering the schedule
guarantees, and let the decisions target the committed rulings.

Stops: ``completed`` once the decide turn is accepted, ``quorum_failed`` when an
adjudicator turn is not. Argue steps that accept no turns do not stop the run,
because the adjudicator can still rule on what the ledger holds.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.errors import ValidationFailed
from protoneo.protocols.base import AgendaItem, Protocol, Step, Stop, TurnKind, Visibility
from protoneo.protocols.state import RunState

__all__ = ["Adversarial", "AdversarialParams", "advocates", "resolve_adjudicator"]

ADVOCATE_TAG = "advocate"

RULE_INSTRUCTIONS = (
    "Rule on each disputed item on your agenda. Emit one ruling per item that targets the "
    "disputed events, with ext.outcome upheld, overturned or unresolved, and give the reason "
    "with citations. Do not decide the criteria in this turn."
)
DECIDE_INSTRUCTIONS = (
    "Decide each criterion on your agenda. Base each decision on your rulings and on the "
    "valid, verified arguments, and target the rulings and stances it rests on."
)


class AdversarialParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rounds: int = Field(default=2, ge=1)
    adjudicator: str | None = None
    """The adjudicator. ``None`` means the only participant with ``adjudicate`` capability."""
    crux_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    visibility: Visibility = "anonymized"


def advocates(state: RunState) -> dict[str, list[str]]:
    """Respond-capable advocates per position, positions and participants sorted."""
    out: dict[str, list[str]] = {}
    for p in sorted(state.spec.participants, key=lambda x: x.participant_id):
        position = p.tags.get(ADVOCATE_TAG, "").strip()
        if position and "respond" in p.capabilities:
            out.setdefault(position, []).append(p.participant_id)
    if len(out) < 2:
        raise ValidationFailed(
            "adversarial needs respond-capable participants tagged 'advocate' with at least "
            f"two distinct positions, found {sorted(out)}"
        )
    return dict(sorted(out.items()))


def resolve_adjudicator(state: RunState, participant_id: str | None) -> str:
    """The adjudicating participant. Raises ``ValidationFailed`` if missing or ambiguous."""
    if participant_id is not None:
        if "adjudicate" not in state.spec.participant(participant_id).capabilities:
            raise ValidationFailed(
                f"participant {participant_id!r} lacks the adjudicate capability"
            )
        return participant_id
    able = [p.participant_id for p in state.spec.participants if "adjudicate" in p.capabilities]
    if len(able) != 1:
        raise ValidationFailed(
            "adversarial needs exactly one participant with the adjudicate capability, "
            f"found {able}; set params.adjudicator"
        )
    return able[0]


def _argue_instructions(position: str, others: list[str]) -> str:
    return (
        f"You argue for the position {position!r}. The other positions are "
        f"{', '.join(repr(o) for o in others)}. Make the strongest case for your position "
        "from the source with citations, challenge the claims made for the other positions, "
        "and answer the challenges addressed to you."
    )


class Adversarial(Protocol):
    name = "adversarial"
    Params = AdversarialParams

    def next(self, state: RunState, params: BaseModel) -> Step | Stop:
        p = self.params_of(params, AdversarialParams)
        judge = resolve_adjudicator(state, p.adjudicator)
        sides = advocates(state)
        phases = [t.phase for s in state.steps for t in state.step_turns(s)[:1]]
        last = state.latest_step()
        if last is not None and phases and phases[-1] in ("rule", "decide"):
            if state.accepted_count(last) == 0:
                return Stop(reason="quorum_failed", detail=f"{phases[-1]} turn not accepted")
            if phases[-1] == "decide":
                return Stop(reason="completed")
            return self._decide(state, p, judge)
        argued = phases.count("argue")
        if argued < p.rounds * len(sides):
            return self._argue(state, p, sides, argued)
        disputed = self._disputed(state, p)
        if disputed:
            return self._adjudicate(state, p, judge, "rule", disputed, RULE_INSTRUCTIONS)
        return self._decide(state, p, judge)

    def _argue(
        self, state: RunState, p: AdversarialParams, sides: dict[str, list[str]], argued: int
    ) -> Step:
        positions = list(sides)
        position = positions[argued % len(positions)]
        others = [o for o in positions if o != position]
        requests = [
            state.request(
                self.name,
                pid,
                TurnKind.RESPOND,
                phase="argue",
                round=argued // len(positions) + 1,
                visibility=p.visibility,
                agenda=[
                    *state.criteria_agenda(),
                    *(
                        AgendaItem(kind="event", ref=e.event_id)
                        for e in state.ledger.open_items(pid)
                    ),
                ],
                instructions=_argue_instructions(position, others),
            )  # fmt: skip
            for pid in sides[position]
        ]
        return Step(requests=requests)

    def _disputed(self, state: RunState, p: AdversarialParams) -> list[AgendaItem]:
        items: list[AgendaItem] = []
        for crux in state.ledger.cruxes(state.spec.criteria, p.crux_threshold):
            if crux.kind == "criterion" and crux.criterion_id is not None:
                items.append(
                    AgendaItem(kind="criterion", ref=crux.criterion_id, note="positions differ")
                )
            elif crux.event_id is not None:
                note = "disputed by " + ", ".join(crux.open_items)
                items.append(AgendaItem(kind="event", ref=crux.event_id, note=note))
        return items

    def _decide(self, state: RunState, p: AdversarialParams, judge: str) -> Step | Stop:
        if not state.spec.criteria:
            return Stop(reason="completed", detail="no criteria to decide")
        agenda = state.criteria_agenda()
        return self._adjudicate(state, p, judge, "decide", agenda, DECIDE_INSTRUCTIONS)

    def _adjudicate(
        self,
        state: RunState,
        p: AdversarialParams,
        judge: str,
        phase: str,
        agenda: list[AgendaItem],
        instructions: str,
    ) -> Step:
        request = state.request(
            self.name, judge, TurnKind.ADJUDICATE, phase=phase, round=0,
            visibility="open", agenda=agenda, instructions=instructions,
        )  # fmt: skip
        return Step(requests=[request])
