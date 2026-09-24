"""I-11: a confidential run reaches no cloud model and no network tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from protoneo.core.errors import ConfidentialityViolation
from protoneo.core.spec import RunSpec
from protoneo.llm.testing import ScriptedLLM, default_model_info
from protoneo.tools.base import ToolContext, ToolResult, ToolSpec
from protoneo.tools.registry import default_tool_registry


class _NetworkTool:
    spec = ToolSpec(
        name="net.fetch", description="Fetch a URL.", parameters={"type": "object"}, network=True
    )

    def available(self, ctx: ToolContext) -> bool:
        return True

    async def call(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return ToolResult(content="")


def _with_participant(spec: RunSpec, **update: Any) -> RunSpec:
    first = spec.participants[0].model_copy(update=update)
    return spec.model_copy(update={"participants": [first, *spec.participants[1:]]})


async def test_cloud_model_in_confidential_spec_is_rejected(kit: Any, tmp_path: Path) -> None:
    cloud = default_model_info("cloud/x").model_copy(update={"locality": "cloud"})
    llm = ScriptedLLM(models={"cloud/x": cloud})
    h = await kit.open(tmp_path / "protoneo.db", llm, ingest=False)
    spec = _with_participant(kit.spec(kit.INDEPENDENT), model="cloud/x")
    assert spec.confidentiality == "confidential"

    with pytest.raises(ConfidentialityViolation):
        await h.svc.create(spec, app="generic")
    assert await h.store.runs.list() == []

    standard = spec.model_copy(update={"confidentiality": "standard"})
    assert (await h.svc.create(standard, app="generic")).status == "created"
    await h.close()


async def test_network_tool_in_confidential_spec_is_rejected(kit: Any, tmp_path: Path) -> None:
    tools = default_tool_registry()
    tools.register(_NetworkTool)
    h = await kit.open(tmp_path / "protoneo.db", kit.scripted(), tools=tools, ingest=False)
    spec = _with_participant(kit.spec(kit.INDEPENDENT), tools=["net.fetch"])

    with pytest.raises(ConfidentialityViolation):
        await h.svc.create(spec, app="generic")
    assert await h.store.runs.list() == []
    await h.close()
