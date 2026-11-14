"""The active lineup, switchable while the server runs (D-43).

``ActiveLineup`` holds the lineup new work resolves roles from. ``use`` makes
another lineup active: its declared model infos are added to the gateways and
its routes to the node gate, then it becomes ``current``. Nothing is removed,
so a run still calling a route of the previous lineup keeps that route's
context window, capabilities and node. A run's seats are bound in its RunSpec
at launch and never follow a switch; apps that resolve roles after launch pin
the lineup they launched with by storing a snapshot of it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol, runtime_checkable

from protoneo.llm.lineup import Lineup
from protoneo.llm.node_gate import NodeGate
from protoneo.llm.types import ModelInfo

__all__ = ["ActiveLineup", "Declares", "as_active"]


@runtime_checkable
class Declares(Protocol):
    def declare(self, model_info: Mapping[str, ModelInfo]) -> None: ...


class ActiveLineup:
    def __init__(
        self,
        lineup: Lineup | None,
        *,
        gateways: Sequence[Declares] = (),
        node_gate: NodeGate | None = None,
    ) -> None:
        self._current = lineup
        self._gateways = list(gateways)
        self._node_gate = node_gate
        self._slots = dict(lineup.node_slots()) if lineup is not None else {}

    @property
    def current(self) -> Lineup | None:
        return self._current

    def use(self, lineup: Lineup) -> None:
        infos = lineup.model_infos()
        for gateway in self._gateways:
            gateway.declare(infos)
        self._slots.update(lineup.node_slots())
        if self._node_gate is not None:
            self._node_gate.configure(self._slots)
        self._current = lineup


def as_active(lineup: Lineup | ActiveLineup | None) -> ActiveLineup:
    """A fixed lineup, or none, as a holder that never switches; a holder as itself."""
    return lineup if isinstance(lineup, ActiveLineup) else ActiveLineup(lineup)
