"""Validated programs kept per kernel context, so reads stop re-parsing and re-validating.

A built-in program is parsed again once its YAML file's mtime or size changes. A
stored body or a run's program snapshot is validated once per distinct value. The
persona files a program names are app code, so their existence is checked when a
program is first validated, not on every read. Programs are frozen models, so the
cached instances are shared.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from apps.review.programs.loader import BUILTINS_DIR, load_program, validate_program
from apps.review.programs.models import Program
from protoneo.sdk import KernelContext

__all__ = ["ProgramCache", "program_cache"]

STATE_KEY = "review_programs"
MAX_VALUES = 64


class ProgramCache:
    def __init__(self) -> None:
        self._builtins: dict[str, tuple[tuple[int, int], Program]] = {}
        self._bodies: dict[str, Program] = {}
        self._snapshots: list[tuple[dict[str, Any], Program]] = []

    def builtin(self, program_id: str) -> Program:
        """``load_program(program_id)``, parsed again only once its file changes."""
        try:
            st = (BUILTINS_DIR / f"{program_id}.yaml").stat()
        except OSError:
            return load_program(program_id)
        stamp = (st.st_mtime_ns, st.st_size)
        seen = self._builtins.get(program_id)
        if seen is None or seen[0] != stamp:
            seen = self._builtins[program_id] = (stamp, load_program(program_id))
        return seen[1]

    def body(self, text: str, decode: Callable[[str], Program]) -> Program:
        """``decode(text)`` for a stored program body, once per distinct body."""
        found = self._bodies.pop(text, None)
        if found is None:
            found = decode(text)
        self._bodies[text] = found
        if len(self._bodies) > MAX_VALUES:
            del self._bodies[next(iter(self._bodies))]
        return found

    def snapshot(self, data: dict[str, Any], *, origin: str) -> Program:
        """``validate_program(data)`` for a run's program snapshot, once per distinct value."""
        for i, (seen, program) in enumerate(self._snapshots):
            if seen == data:
                if i:
                    self._snapshots.insert(0, self._snapshots.pop(i))
                return program
        program = validate_program(data, origin=origin)
        self._snapshots.insert(0, (copy.deepcopy(data), program))
        del self._snapshots[MAX_VALUES:]
        return program


def program_cache(ctx: KernelContext) -> ProgramCache:
    """This context's cache, made on first use."""
    found = ctx.app_state.get(STATE_KEY)
    if not isinstance(found, ProgramCache):
        found = ctx.app_state[STATE_KEY] = ProgramCache()
    return found
