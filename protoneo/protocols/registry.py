"""The protocol registry: names to protocol classes.

A registry is an ordinary object passed through the kernel context, never
module state. ``default_registry()`` returns a fresh one holding the built-in
protocols; apps add theirs through the manifest.
"""

from __future__ import annotations

from pydantic import BaseModel, ValidationError

from protoneo.core.errors import Conflict, NotFound, ValidationFailed
from protoneo.core.spec import ProtocolSpec
from protoneo.protocols.adversarial import Adversarial
from protoneo.protocols.base import Protocol
from protoneo.protocols.cross_exam import CrossExam
from protoneo.protocols.delphi import Delphi
from protoneo.protocols.human_gate import HumanGate
from protoneo.protocols.independent import Independent
from protoneo.protocols.moderated_debate import ModeratedDebate
from protoneo.protocols.sequence import Sequence
from protoneo.protocols.synthesize import Synthesize
from protoneo.protocols.vote import Vote

__all__ = ["ProtocolRegistry", "default_registry"]


class ProtocolRegistry:
    def __init__(self) -> None:
        self._classes: dict[str, type[Protocol]] = {}

    def register[C: type[Protocol]](self, cls: C) -> C:
        """Add ``cls`` under ``cls.name``. Usable as a class decorator."""
        existing = self._classes.get(cls.name)
        if existing is not None and existing is not cls:
            raise Conflict(f"protocol {cls.name!r} is already registered")
        self._classes[cls.name] = cls
        return cls

    def get(self, name: str) -> type[Protocol]:
        found = self._classes.get(name)
        if found is None:
            raise NotFound(f"no protocol named {name!r}; known: {self.names()}")
        return found

    def names(self) -> list[str]:
        return sorted(self._classes)

    def build(self, spec: ProtocolSpec) -> tuple[Protocol, BaseModel]:
        """The protocol named by ``spec`` with its validated params."""
        cls = self.get(spec.name)
        try:
            params = cls.Params.model_validate(spec.params)
        except ValidationError as exc:
            errors = [
                f"{'.'.join(map(str, e['loc'])) or '<root>'}: {e['msg']}" for e in exc.errors()
            ]
            raise ValidationFailed(
                f"invalid params for protocol {spec.name!r}", errors=errors
            ) from exc
        protocol = cls.create(self)
        protocol.check(params)
        return protocol, params


def default_registry() -> ProtocolRegistry:
    """A new registry holding the built-in protocols."""
    registry = ProtocolRegistry()
    for cls in (
        Independent,
        Sequence,
        ModeratedDebate,
        CrossExam,
        Delphi,
        Adversarial,
        Vote,
        Synthesize,
        HumanGate,
    ):
        registry.register(cls)
    return registry
