"""Load built-in programs from ``builtins/<program_id>.yaml`` and validate any program."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from apps.review.policy.policy import prompt_exists
from apps.review.programs.models import Program
from protoneo.sdk import NotFound, ValidationFailed

__all__ = [
    "BUILTINS_DIR",
    "builtin_program_ids",
    "load_program",
    "parse_program",
    "validate_program",
]

BUILTINS_DIR = Path(__file__).resolve().parent / "builtins"
_ID = re.compile(r"^[a-z][a-z0-9_]*$")


def builtin_program_ids() -> list[str]:
    return sorted(p.stem for p in BUILTINS_DIR.glob("*.yaml"))


def load_program(program_id: str) -> Program:
    """The built-in program ``program_id``. Raises ``NotFound`` or ``ValidationFailed``."""
    path = BUILTINS_DIR / f"{program_id}.yaml"
    if not _ID.match(program_id) or not path.is_file():
        raise NotFound(f"no built-in program {program_id!r}; known: {builtin_program_ids()}")
    program = parse_program(path.read_text(encoding="utf-8"), origin=path.name)
    if program.program_id != program_id:
        raise ValidationFailed(
            f"{path.name} declares program_id {program.program_id!r}, not {program_id!r}"
        )
    return program.model_copy(update={"source": "built_in"})


def parse_program(text: str, *, origin: str = "<program>") -> Program:
    """Validate a program from YAML text, including that every persona file exists."""
    return validate_program(yaml.safe_load(text), origin=origin)


def validate_program(data: Any, *, origin: str = "<program>") -> Program:
    """Validate a program mapping, including that every persona file exists."""
    if not isinstance(data, dict):
        raise ValidationFailed(f"{origin}: a program must be a mapping")
    try:
        program = Program.model_validate(data)
    except ValidationError as exc:
        errors = [f"{'.'.join(map(str, e['loc'])) or '<root>'}: {e['msg']}" for e in exc.errors()]
        raise ValidationFailed(
            f"{origin}: invalid program: " + "; ".join(errors), errors=errors
        ) from exc
    missing = [r.persona_file for r in program.panel if not prompt_exists(r.persona_file)]
    if missing:
        raise ValidationFailed(f"{origin}: persona files not found: {missing}")
    known = {c.criterion_id for c in program.criteria}
    unknown = sorted({c for r in program.panel for c in r.criteria} - known)
    if unknown:
        raise ValidationFailed(f"{origin}: panel seats score unknown criteria: {unknown}")
    return program
