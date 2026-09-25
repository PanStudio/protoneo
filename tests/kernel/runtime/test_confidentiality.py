"""I-11: a confidential run reaches no cloud model and no network tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from protoneo.core.errors import ConfidentialityViolation
from protoneo.core.spec import RunSpec
from protoneo.llm.auth_store import AuthStore
from protoneo.llm.codex_oauth import CodexAuth
from protoneo.llm.gateway_codex import CodexGateway
from protoneo.llm.gateway_composite import CompositeGateway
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


async def test_subscription_route_in_confidential_spec_is_rejected(
    kit: Any, tmp_path: Path
) -> None:
    """``codex/`` routes run on OpenAI's cloud, so the composite gateway reports them cloud."""
    offline = httpx.MockTransport(lambda request: httpx.Response(500))
    codex = CodexGateway(CodexAuth(AuthStore(tmp_path), transport=offline), catalog=list)
    llm = CompositeGateway(kit.scripted(), {"codex/": codex})
    assert llm.capabilities("codex/gpt-5.4").locality == "cloud"
    h = await kit.open(tmp_path / "protoneo.db", llm, ingest=False)
    spec = _with_participant(kit.spec(kit.INDEPENDENT), model="codex/gpt-5.4")

    with pytest.raises(ConfidentialityViolation, match="codex/gpt-5.4"):
        await h.svc.create(spec, app="generic")
    assert await h.store.runs.list() == []
    standard = spec.model_copy(update={"confidentiality": "standard"})
    assert (await h.svc.create(standard, app="generic")).status == "created"
    await h.close()
