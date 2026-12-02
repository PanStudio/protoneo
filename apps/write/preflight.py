"""Pin PanCode's route and writing agent before launching an editing turn."""

from __future__ import annotations

import asyncio
import ipaddress
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from apps.write.errors import AgentUnavailable
from protoneo.sdk import KernelContext, ValidationFailed

# PanWrite's revision writer, used when it is installed and the turn names none.
DEFAULT_WRITER = "panwrite-section-writer"
# The writer name that asks for PanCode's main agent in change mode.
MAIN_AGENT = "main"
# The tools a dispatched writer may need: no more than a main-agent turn's local read and edit,
# so neither a shell nor the web can carry a manuscript off the machine.
_WRITER_TOOLS = frozenset({
    "read", "write", "edit", "grep", "find", "ls", "code_nav", "context", "ledger", "limitation",
})


@dataclass(frozen=True)
class AgentSelection:
    target_id: str
    model_id: str
    locality: str
    writer: str | None = None


@dataclass(frozen=True)
class Writer:
    id: str
    name: str
    description: str


def _local_writer(row: dict[str, Any]) -> bool:
    """Whether every tool the recipe requires or may use, each anyOf choice included, is local."""
    needs = row.get("toolRequirements")
    if not isinstance(needs, dict):
        return False
    names: list[object] = []
    for entry in [*(needs.get("required") or []), *(needs.get("optional") or [])]:
        names += (entry.get("anyOf") or [None]) if isinstance(entry, dict) else [entry]
    return all(name in _WRITER_TOOLS for name in names)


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
    def __init__(self, executable: str = "pancode") -> None:
        self.executable = executable

    async def _json(self, cwd: Path, *args: str) -> Any:
        try:
            process = await asyncio.create_subprocess_exec(
                self.executable, *args, cwd=cwd,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise AgentUnavailable("pancode is not installed or is missing from PATH") from exc
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=20)
        except TimeoutError as exc:
            process.kill()
            await process.wait()
            raise AgentUnavailable("pancode configuration inspection timed out") from exc
        if process.returncode != 0:
            raise AgentUnavailable(f"pancode {args[0]} failed")
        try:
            return json.loads(stdout)
        except ValueError as exc:
            raise AgentUnavailable("pancode returned invalid JSON") from exc

    async def writers(self, cwd: Path) -> list[Writer]:
        """Installed recipes that edit a workspace with local tools only, PanWrite's among them."""
        rows = await self._json(cwd, "agents", "list", "--json")
        if not isinstance(rows, list):
            return []
        return [
            Writer(row["id"], str(row.get("name") or row["id"]), str(row.get("description", "")))
            for row in rows
            if isinstance(row, dict) and isinstance(row.get("id"), str)
            and row.get("capabilityClass") == "workspace-edit" and _local_writer(row)
        ]

    async def _writer(self, cwd: Path, requested: str | None) -> str | None:
        if requested == MAIN_AGENT:
            return None
        ids = {writer.id for writer in await self.writers(cwd)}
        if requested is None:
            return DEFAULT_WRITER if DEFAULT_WRITER in ids else None
        if requested not in ids:
            raise ValidationFailed(f"pancode has no workspace-editing agent {requested!r}")
        return requested

    async def resolve(
        self, ctx: KernelContext, cwd: Path, writer: str | None = None
    ) -> AgentSelection:
        plan = await self._json(
            cwd, "run", "--dry-run", "--output-format", "json", "--cwd", str(cwd),
            "--", "preflight",
        )
        route = plan.get("plan", {}).get("route") if isinstance(plan, dict) else None
        if not isinstance(route, dict) or not isinstance(route.get("connection"), str):
            raise AgentUnavailable("pancode has no effective chat route")
        connection, model = route["connection"], route.get("model")
        if not isinstance(model, str) or not model:
            raise AgentUnavailable("pancode has no effective model")
        data = await self._json(cwd, "connections", "--json")
        row = next(
            (row for row in data.get("connections", []) if isinstance(row, dict)
             and isinstance(row.get("connection"), dict)
             and row["connection"].get("id") == connection),
            None,
        ) if isinstance(data, dict) else None
        if row is None:
            raise AgentUnavailable(f"pancode connection {connection!r} is unavailable")
        runtime = row.get("runtime")
        if not isinstance(runtime, dict):
            runtime = {}
        locality = _endpoint_locality(row["connection"].get("url"))
        if row.get("tier") in ("cloud", "subscription") or runtime.get("kind") != "http":
            locality = "cloud"
        if locality != "cloud" and row.get("tier") == "protocol":
            # A LAN proxy may forward to a hosted model. Require the same route
            # to be declared in ProtoNeo's local lineup before trusting it.
            lineup = ctx.lineup.model_infos() if ctx.lineup is not None else {}
            if model not in lineup or ctx.llm.capabilities(model).locality == "cloud":
                locality = "cloud"
        return AgentSelection(
            target_id=connection, model_id=model, locality=locality,
            writer=await self._writer(cwd, writer),
        )
