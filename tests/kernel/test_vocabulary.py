"""Rule 2: kernel code under protoneo/ contains no domain vocabulary (invariant I-2)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
KERNEL_ROOT = REPO_ROOT / "protoneo"

BANNED_WORDS = (
    "paper",
    "review",
    "reviewer",
    "manuscript",
    "conference",
    "venue",
    "submission",
    "rebuttal",
    "meta_review",
    "pc_chair",
    "author",
    "grade",
)

# A word matches when it is not glued to other letters or digits. Underscores and
# camelCase humps count as separators, so `paper_id` and `PaperView` both match
# while `preview`, `upgrade` and `authorization` do not.
_BANNED_RE = re.compile(
    r"(?<![a-z0-9])("
    + "|".join(re.escape(w) for w in sorted(BANNED_WORDS, key=len, reverse=True))
    + r")s?(?![a-z0-9])",
    re.IGNORECASE,
)
_CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

# Legacy files that held domain vocabulary when the gate was introduced (S0.01).
# The list only shrinks. S6.04 empties it when the legacy code is deleted.
FROZEN_LEGACY_EXCLUDES: tuple[str, ...] = (
    "protoneo/agents/base.py",
    "protoneo/agents/protocol.py",
    "protoneo/api/pipeline_control.py",
    "protoneo/api/routes.py",
    "protoneo/deliberation/patterns.py",
    "protoneo/deliberation/session.py",
    "protoneo/knowledge/coref_resolver.py",
    "protoneo/knowledge/graph.py",
    "protoneo/knowledge/graph_extractor.py",
    "protoneo/knowledge/graph_verifier.py",
    "protoneo/knowledge/metadata.py",
    "protoneo/knowledge/ontology.py",
    "protoneo/knowledge/parser.py",
    "protoneo/knowledge/parsers/docling_parser.py",
    "protoneo/knowledge/pipeline.py",
    "protoneo/knowledge/visual_evidence.py",
    "protoneo/llm/benchmark.py",
    "protoneo/llm/discovery.py",
    "protoneo/llm/model_catalog.py",
    "protoneo/llm/policies.py",
    "protoneo/llm/settings.py",
    "protoneo/tools/__init__.py",
    "protoneo/tools/graph_query.py",
    "protoneo/tools/semantic_scholar.py",
    "protoneo/tools/types.py",
    "protoneo/tools/web_search.py",
)


def find_violations(root: Path, excludes: tuple[str, ...] = ()) -> list[str]:
    """Return `path:line: word` for every banned word in Python files under root."""
    excluded = set(excludes)
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root.parent).as_posix()
        if rel in excluded:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for match in _BANNED_RE.finditer(_CAMEL_RE.sub(" ", line)):
                found.append(f"{rel}:{lineno}: {match.group(0)}")
    return found


def test_kernel_has_no_domain_vocabulary() -> None:
    violations = find_violations(KERNEL_ROOT, FROZEN_LEGACY_EXCLUDES)
    assert not violations, "Domain vocabulary in kernel code (rule 2):\n" + "\n".join(violations)


def test_frozen_excludes_point_at_existing_files() -> None:
    missing = [rel for rel in FROZEN_LEGACY_EXCLUDES if not (REPO_ROOT / rel).is_file()]
    assert not missing, f"Remove stale FROZEN_LEGACY_EXCLUDES entries: {missing}"


def test_scan_catches_planted_word(tmp_path: Path) -> None:
    root = tmp_path / "protoneo"
    root.mkdir()
    (root / "clean.py").write_text("def preview(upgrade, authorization):\n    return None\n")
    (root / "planted.py").write_text("x = 1\nassigned_reviewer = None  # who reads it\n")
    assert find_violations(root) == ["protoneo/planted.py:2: reviewer"]


@pytest.mark.parametrize(
    "text",
    [
        "paper_id",
        "PaperView",
        "reviewId",
        "REVIEWS",
        "pc_chair",
        "meta_review",
        "grades",
        "the authors",
    ],
)
def test_scan_matches_identifier_and_plural_forms(text: str) -> None:
    assert _BANNED_RE.search(_CAMEL_RE.sub(" ", text))
