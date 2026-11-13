"""Real source-pinned reader evaluation. No run recovery or deliberation is started."""

import os
from pathlib import Path

import pytest

from protoneo.eval.reading import ReadingDataset
from scripts.reading_eval import _save, evaluate_dataset, evaluation_client


async def test_reader_live(tmp_path: Path) -> None:
    cases = os.environ.get("PROTONEO_READING_CASES")
    if not cases:
        pytest.skip("set PROTONEO_READING_CASES to a private source-pinned question set")
    dataset = ReadingDataset.model_validate_json(Path(cases).read_text())
    repeats = int(os.environ.get("PROTONEO_READING_REPEATS", "1"))
    home = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser()
    async with evaluation_client(home, "http://127.0.0.1:5023", True) as client:
        result = await evaluate_dataset(client, dataset, measure_first_token=False, repeats=repeats)
    result["transport"] = "in_process"
    output = tmp_path / "reading-results.json"
    _save(output, result)
    print(result["summary"])
    print(f"Results: {output}")
    assert result["summary"]["passed"] == len(dataset.cases) * repeats
