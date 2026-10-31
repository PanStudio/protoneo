"""Decision programs: who sits on the panel and how many argue rounds a decision gets.

A program is a YAML file under ``apps/decision/programs/``. The options are not part
of the program; the user gives them at launch, and ``criteria_for`` turns them into the
categorical ``choice`` criterion plus the boolean ``record_supports_decision``.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from protoneo.sdk import Criterion, NotFound, Scale, ValidationFailed

__all__ = [
    "CHOICE",
    "SUPPORTED",
    "DecisionProgram",
    "Option",
    "Seat",
    "criteria_for",
    "list_programs",
    "load_program",
    "parse_options",
]

PROGRAMS = Path(__file__).resolve().parent / "programs"
CHOICE = "choice"
SUPPORTED = "record_supports_decision"
_ID = r"^[A-Za-z0-9_-]{1,40}$"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Option(_Model):
    option_id: str = Field(pattern=_ID)
    label: str = ""

    def describe(self) -> str:
        return f"{self.option_id} ({self.label})" if self.label else self.option_id


class Seat(_Model):
    role_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    display_role: str
    lineup_role: str
    persona: str


class DecisionProgram(_Model):
    program_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str
    description: str = ""
    assessors: list[Seat] = Field(min_length=1)
    advocate_lineup_roles: list[str] = Field(min_length=1)
    """Lineup roles cycled over the options, so advocates spread across models."""
    advocate_persona: str
    adjudicator: Seat
    writer_lineup_role: str = "report_writer"
    rounds: int = Field(default=1, ge=1, le=4)


def load_program(program_id: str) -> DecisionProgram:
    path = PROGRAMS / f"{program_id}.yaml"
    if not path.is_file():
        raise NotFound(f"no decision program {program_id!r}; known: {list_programs()}")
    return validate_program(yaml.safe_load(path.read_text(encoding="utf-8")), str(path))


def validate_program(data: object, origin: str) -> DecisionProgram:
    try:
        return DecisionProgram.model_validate(data)
    except ValidationError as exc:
        errors = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        raise ValidationFailed(f"invalid decision program {origin}", errors=errors) from exc


def list_programs() -> list[str]:
    return sorted(p.stem for p in PROGRAMS.glob("*.yaml"))


def parse_options(items: list[str]) -> list[Option]:
    """``["A=Postgres table", "B"]`` to options. Needs at least two distinct IDs."""
    options = []
    for item in items:
        option_id, _, label = item.partition("=")
        try:
            options.append(Option(option_id=option_id.strip(), label=label.strip()))
        except ValidationError as exc:
            raise ValidationFailed(f"invalid option {item!r}: use ID or ID=label") from exc
    check_options(options)
    return options


def check_options(options: list[Option]) -> None:
    ids = [o.option_id for o in options]
    if len(ids) < 2 or len({i.lower() for i in ids}) != len(ids):
        raise ValidationFailed(
            f"a decision needs at least two options that differ ignoring case, got {ids}"
        )


def criteria_for(options: list[Option]) -> list[Criterion]:
    check_options(options)
    listed = "; ".join(o.describe() for o in options)
    return [
        Criterion(
            criterion_id=CHOICE, title="Option the evidence favors",
            description=f"Which option best meets the decision drivers on the record's "
            f"evidence, all costs counted? Options: {listed}.",
            scale=Scale(kind="categorical", options=[o.option_id for o in options]),
            decision_rule="majority",
        ),
        Criterion(
            criterion_id=SUPPORTED, title="Record supports its decision",
            description="Does the record's own evidence, appendices included, support the "
            "option it chooses and the reasons it gives?",
            scale=Scale(kind="boolean"), decision_rule="majority",
        ),
    ]  # fmt: skip
