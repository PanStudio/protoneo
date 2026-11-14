"""Built-in programs validate, and invalid programs fail with a named problem."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from apps.review.programs import (
    Program,
    builtin_program_ids,
    cache,
    load_program,
    loader,
    parse_program,
)
from apps.review.programs.cache import ProgramCache
from apps.review.programs.loader import BUILTINS_DIR
from protoneo.core.errors import NotFound, ValidationFailed
from protoneo.core.spec import RunSpec
from protoneo.protocols.registry import default_registry


@pytest.mark.parametrize("program_id", builtin_program_ids())
def test_builtin_program_validates(
    program_id: str, build_spec: Callable[[Program], RunSpec]
) -> None:
    program = load_program(program_id)
    default_registry().build(program.protocol)
    build_spec(program)


def test_adaptive_venue_shape() -> None:
    program = load_program("adaptive_venue")
    assert [c.criterion_id for c in program.criteria] == [
        "overall_merit", "soundness", "novelty", "presentation",
    ]  # fmt: skip
    assert all(c.decision_rule == "median" for c in program.criteria)
    merit = program.criteria[0].scale
    assert merit.levels() == [1, 2, 3, 4, 5]
    assert [merit.label_for(v) for v in (1, 3, 5)] == ["Reject", "Borderline", "Strong accept"]
    assert program.role("synthesizer").capabilities == {"synthesize"}
    assert program.role("skeptic").lineup_role == "panel.skeptic"
    debate = program.protocol.params["phases"][1]
    assert debate["name"] == "moderated_debate"
    assert debate["params"]["max_steps"] == 4


def _variant(**changes: object) -> str:
    data = yaml.safe_load((BUILTINS_DIR / "adaptive_venue.yaml").read_text(encoding="utf-8"))
    data.update(changes)
    return yaml.safe_dump(data)


def _panel() -> list[dict[str, object]]:
    data = yaml.safe_load((BUILTINS_DIR / "adaptive_venue.yaml").read_text(encoding="utf-8"))
    panel: list[dict[str, object]] = data["panel"]
    return panel


def test_duplicate_role_ids_fail() -> None:
    panel = _panel()
    with pytest.raises(ValidationFailed, match="duplicate role_id"):
        parse_program(_variant(panel=[*panel, panel[0]]))


def test_chair_rule_needs_a_synthesizer() -> None:
    data = yaml.safe_load(_variant())
    data["criteria"][0]["decision_rule"] = "chair"
    data["panel"] = data["panel"][:4]
    data["protocol"]["params"]["phases"] = data["protocol"]["params"]["phases"][:2]
    with pytest.raises(ValidationFailed, match="decision_rule 'chair' but no role"):
        parse_program(yaml.safe_dump(data))


def test_synthesize_phase_needs_one_synthesizer() -> None:
    with pytest.raises(ValidationFailed, match="exactly one synthesize role"):
        parse_program(_variant(panel=_panel()[:4]))


def test_inconsistent_scale_fails() -> None:
    data = yaml.safe_load(_variant())
    data["criteria"][0]["scale"]["labels"] = ["Reject", "Accept"]
    with pytest.raises(ValidationFailed, match="2 labels for 5 levels"):
        parse_program(yaml.safe_dump(data))


def test_missing_persona_file_fails() -> None:
    panel = _panel()
    panel[0]["persona_file"] = "nobody.md"
    with pytest.raises(ValidationFailed, match="persona files not found"):
        parse_program(_variant(panel=panel))


def test_unknown_program_is_not_found() -> None:
    with pytest.raises(NotFound, match="adaptive_venue"):
        load_program("no_such_program")


def test_cache_parses_a_builtin_again_only_once_it_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "self_check.yaml"
    path.write_text((BUILTINS_DIR / "self_check.yaml").read_text())
    monkeypatch.setattr(loader, "BUILTINS_DIR", tmp_path)
    monkeypatch.setattr(cache, "BUILTINS_DIR", tmp_path)
    programs = ProgramCache()
    first = programs.builtin("self_check")
    assert programs.builtin("self_check") is first
    path.write_text(yaml.safe_dump({**yaml.safe_load(path.read_text()), "name": "Renamed"}))
    assert programs.builtin("self_check").name == "Renamed"


def test_cache_validates_a_snapshot_once_per_value() -> None:
    data = load_program("self_check").model_dump(mode="json")
    programs = ProgramCache()
    first = programs.snapshot(data, origin="snapshot")
    data["name"] = "Edited"
    edited = programs.snapshot(data, origin="snapshot")
    assert edited.name == "Edited" and edited is not first
    data["name"] = first.name
    assert programs.snapshot(data, origin="snapshot") is first
