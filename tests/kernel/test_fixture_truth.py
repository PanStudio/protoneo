"""Ground-truth files for synthetic source fixtures must quote their fixture verbatim.

Later citation verification matches quotes against single spans, so every quote
must appear inside one line (one Markdown paragraph, heading or table row).
"""

from pathlib import Path

import pytest
import yaml

SOURCES = Path(__file__).resolve().parent.parent / "fixtures" / "sources"
TRUTH_FILES = sorted(SOURCES.glob("*.truth.yaml"))
EXPECTED = {
    "synthetic_systems_paper",
    "synthetic_student_essay",
    "synthetic_proposal",
    "synthetic_adr",
}
ITEM_KEYS = {"id", "kind", "summary", "quotes"}
DEFECT_KEYS = ITEM_KEYS | {"severity", "should_catch"}
SEVERITIES = {"minor", "moderate", "major"}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_expected_fixtures_present() -> None:
    stems = {p.name.removesuffix(".truth.yaml") for p in TRUTH_FILES}
    assert EXPECTED <= stems
    for stem in stems:
        assert (SOURCES / f"{stem}.md").is_file()


@pytest.mark.parametrize("path", TRUTH_FILES, ids=lambda p: p.name)
def test_truth_header_declares_synthetic(path: Path) -> None:
    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert header.startswith("#") and "Synthetic fixture" in header


@pytest.mark.parametrize("path", TRUTH_FILES, ids=lambda p: p.name)
def test_truth_schema(path: Path) -> None:
    truth = _load(path)
    assert truth["source"] == path.name.removesuffix(".truth.yaml") + ".md"
    assert truth["defects"], "a fixture needs at least one planted defect"
    assert len(truth["strengths"]) >= 3
    ids = [item["id"] for item in truth["defects"] + truth["strengths"]]
    assert len(ids) == len(set(ids))
    for defect in truth["defects"]:
        assert DEFECT_KEYS <= defect.keys(), defect.get("id")
        assert defect["severity"] in SEVERITIES
        assert isinstance(defect["should_catch"], bool)
    for strength in truth["strengths"]:
        assert ITEM_KEYS <= strength.keys(), strength.get("id")


@pytest.mark.parametrize("path", TRUTH_FILES, ids=lambda p: p.name)
def test_quotes_are_verbatim(path: Path) -> None:
    truth = _load(path)
    lines = (SOURCES / truth["source"]).read_text(encoding="utf-8").splitlines()
    missing = []
    for item in truth["defects"] + truth["strengths"]:
        assert item["quotes"], f"{item['id']} has no quotes"
        for quote in item["quotes"]:
            if not any(quote in line for line in lines):
                missing.append(f"{item['id']}: {quote!r}")
    assert not missing, "quotes not found verbatim in one line:\n" + "\n".join(missing)
