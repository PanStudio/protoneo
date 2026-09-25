"""Pin the agent's effective model before launching an editing turn."""

from __future__ import annotations

import asyncio
import ipaddress
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from apps.write.errors import AgentUnavailable, WriteCloudModel
from protoneo.sdk import KernelContext


@dataclass(frozen=True)
class AgentSelection:
    target_id: str
    model_id: str
    locality: str


def _endpoint_locality(url: object) -> str:
    if not isinstance(url, str):
        return "cloud"
    parsed = urlsplit(url)
    host = parsed.hostname
    if parsed.scheme not in ("http", "https") or not host:
        return "cloud"
    if host in ("localhost", "localhost.localdomain"):
        return "local"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "lan" if host.endswith((".local", ".lan", ".internal")) else "cloud"
    if address.is_loopback:
        return "local"
    return "lan" if address.is_private and not address.is_link_local else "cloud"


class AgentPreflight:
    def __init__(self, executable: str = "coding-agent") -> None:
        self.executable = executable

    async def _json(self, cwd: Path, *args: str) -> dict[str, Any]:
        try:
            process = await asyncio.create_subprocess_exec(
                self.executable, *args, cwd=cwd,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise AgentUnavailable("coding-agent is not installed or is missing from PATH") from exc
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=10)
        except TimeoutError as exc:
            process.kill()
            await process.wait()
            raise AgentUnavailable("coding-agent configuration inspection timed out") from exc
        if process.returncode != 0:
            raise AgentUnavailable("coding-agent configuration inspection failed")
        try:
            data = json.loads(stdout)
        except ValueError as exc:
            raise AgentUnavailable("coding-agent returned invalid configuration JSON") from exc
        if not isinstance(data, dict):
            raise AgentUnavailable("coding-agent returned invalid configuration JSON")
        return data

    async def resolve(self, ctx: KernelContext, cwd: Path) -> AgentSelection:
        config = await self._json(cwd, "config", "inspect", "--json")
        chat = next(
            (row.get("value") for row in config.get("settings", [])
             if isinstance(row, dict) and row.get("key") == "chat"), None,
        )
        if not isinstance(chat, dict) or not isinstance(chat.get("target"), str):
            raise AgentUnavailable("coding-agent has no effective chat target")
        target_id = chat["target"]
        data = await self._json(cwd, "targets", "--json", "--target", target_id)
        rows = data.get("targets")
        if not isinstance(rows, list) or len(rows) != 1:
            raise AgentUnavailable(f"coding-agent target {target_id!r} is unavailable")
        row = rows[0]
        if not isinstance(row, dict):
            raise AgentUnavailable("coding-agent returned invalid target details")
        target, runtime = row.get("target"), row.get("runtime")
        if not isinstance(target, dict) or not isinstance(runtime, dict):
            raise AgentUnavailable("coding-agent returned invalid target details")
        model = chat.get("model") or target.get("defaultModel")
        if not isinstance(model, str) or not model:
            raise AgentUnavailable("coding-agent has no effective model")
        locality = _endpoint_locality(target.get("url"))
        if row.get("tier") == "cloud" or runtime.get("kind") != "http":
            locality = "cloud"
        if locality != "cloud" and row.get("tier") == "protocol":
            # A LAN proxy may forward to a hosted model. Require the same route
            # to be declared in ProtoNeo's local lineup before trusting it.
            lineup = ctx.lineup.model_infos() if ctx.lineup is not None else {}
            if model not in lineup or ctx.llm.capabilities(model).locality == "cloud":
                locality = "cloud"
        if locality == "cloud":
            raise WriteCloudModel(
                f"Agent target {target_id!r} model {model!r} is not verified local or LAN"
            )
        return AgentSelection(target_id=target_id, model_id=model, locality=locality)
