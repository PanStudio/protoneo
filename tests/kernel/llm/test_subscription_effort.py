"""A lineup's thinking entry reaches the subscription routes as their own effort control.

claude/ routes run the Claude CLI, which takes ``--effort``; codex/ routes send
``reasoning.effort`` in the request body. Both must carry the level the lineup sets for the
model, and the lineup's thinking-off default must not leak into a model that thinks.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

from protoneo.llm.auth_store import AuthStore
from protoneo.llm.codex_oauth import CodexAuth
from protoneo.llm.gateway_claude_sdk import ClaudeSdkGateway
from protoneo.llm.gateway_codex import CodexGateway
from protoneo.llm.lineup import Lineup
from protoneo.llm.types import ChatMessage, LLMRequest

CLAUDE = "claude-opus-5-5"
CODEX = "gpt-6.1-terra"
CATALOG = [{"id": CODEX, "display_name": "Terra", "context_length": 500000,
            "supported_reasoning_efforts": ["low", "medium", "high", "xhigh"]}]  # fmt: skip


def _lineup(effort: str) -> Lineup:
    def model(route: str, family: str, thinking: bool) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "route": route, "node": "cloud", "family": family, "context_window": 200000,
            "capabilities": {"tools": True, "json_schema": True, "reasoning": True},
            "max_tokens": 32000,
        }  # fmt: skip
        if thinking:
            entry["thinking"] = {"reasoning_effort": effort}
        return entry

    return Lineup.model_validate({
        "name": "effort",
        "thinking_off": {"reasoning_effort": "none",
                         "chat_template_kwargs": {"enable_thinking": False}},
        "nodes": {"cloud": {"resident_models": 8}},
        "models": {
            "opus": model(f"claude/{CLAUDE}", "claude", True),
            "terra": model(f"codex/{CODEX}", "gpt", True),
            "plain": model(f"claude/{CLAUDE}", "claude", False),
        },
        "roles": {"panel": {"technical": "opus", "novelty": "terra", "clarity": "plain"}},
        "phase_order": ["panel"],
    })  # fmt: skip


def _request(lineup: Lineup, role: str) -> LLMRequest:
    binding = lineup.resolve(role)
    return LLMRequest(
        model=binding.route, inference=binding.inference,
        messages=[ChatMessage(role="system", content="S"), ChatMessage(role="user", content="U")],
    )  # fmt: skip


async def _claude_command(req: LLMRequest, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    monkeypatch.setattr("protoneo.llm.gateway_claude_sdk.shutil.which", lambda _: "/usr/bin/claude")
    seen: list[Any] = []

    async def query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        seen.append(options)
        yield AssistantMessage(content=[TextBlock(text="ok")], model=CLAUDE)
        yield ResultMessage(
            subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1,
            session_id="s", stop_reason="end_turn", result="ok",
            usage={"input_tokens": 1, "output_tokens": 1},
        )  # fmt: skip

    await ClaudeSdkGateway(query_fn=query).generate(req)
    return SubprocessCLITransport(prompt="U", options=seen[0])._build_command()


async def _codex_reasoning(req: LLMRequest, home: Path, codex: Any) -> Any:
    codex.logged_in(home)
    sent: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content).get("reasoning"))
        return codex.sse(*codex.text_events(CODEX, "ok"))

    auth = CodexAuth(AuthStore(home), transport=httpx.MockTransport(handler))
    gateway = CodexGateway(auth, catalog=lambda: CATALOG, transport=httpx.MockTransport(handler))
    await gateway.generate(req)
    return sent[0]


@pytest.mark.parametrize("effort", ["medium", "high"])
async def test_lineup_thinking_reaches_claude_and_codex_as_their_effort(
    effort: str, tmp_path: Path, codex: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    lineup = _lineup(effort)
    command = await _claude_command(_request(lineup, "panel.technical"), monkeypatch)
    assert command[command.index("--effort") + 1] == effort
    reasoning = await _codex_reasoning(_request(lineup, "panel.novelty"), tmp_path, codex)
    assert reasoning == {"effort": effort}


async def test_a_model_without_thinking_asks_claude_for_its_lowest_effort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = await _claude_command(_request(_lineup("medium"), "panel.clarity"), monkeypatch)
    assert command[command.index("--effort") + 1] == "low"
