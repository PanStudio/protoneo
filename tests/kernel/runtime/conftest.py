"""A runtime harness: a real store file, the real TurnExecutor, ScriptedLLM and GenericPolicy.

Assessors each state a value on ``q1``; the synthesizer writes a note.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from protoneo.core.scale import Scale
from protoneo.core.spec import (
    Budget,
    Criterion,
    ParticipantSpec,
    ProtocolSpec,
    RunSpec,
    Span,
)
from protoneo.llm.gateway import LLMGateway, TokenCallback
from protoneo.llm.testing import ScriptedLLM
from protoneo.llm.types import LLMRequest, LLMResult, ModelInfo
from protoneo.policy.generic import GenericPolicy
from protoneo.protocols.registry import default_registry
from protoneo.runtime.events import EventService
from protoneo.runtime.service import RunService
from protoneo.runtime.tokens import TokenHub
from protoneo.sources.parsers import parse
from protoneo.sources.service import SourceService
from protoneo.store import Store
from protoneo.tools.registry import ToolRegistry, default_tool_registry

FIXTURE = Path(__file__).parents[2] / "fixtures" / "sources" / "synthetic_proposal.md"
ASSESSORS = ("p_a", "p_b", "p_c")
VALUES = {"p_a": 2, "p_b": 3, "p_c": 4}


def _event(kind: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "local_id": "c1", "kind": kind, "targets": [], "addressed_to": [],
        "criterion_id": None, "text": "", "value": None, "confidence": None,
        "citations": [], "tags": [], "ext": {"outcome": None},
    }  # fmt: skip
    return base | kw


def respond(req: LLMRequest) -> dict[str, Any]:
    """The scripted answer for a turn, chosen by the request tags."""
    pid = req.tags["participant_id"]
    if req.tags["kind"] == "synthesize":
        return {"events": [_event("note", text="The panel is split on feasibility.")]}
    stance = _event("stance", criterion_id="q1", value=VALUES[pid], confidence=0.7, text="ok")
    return {"events": [stance]}


def make_spec(protocol: ProtocolSpec, **budget: Any) -> RunSpec:
    panel = [
        ParticipantSpec(
            participant_id=p, kind="ai", role="member", model="local/m", capabilities={"assess"}
        )
        for p in ASSESSORS
    ]
    synth = ParticipantSpec(
        participant_id="p_syn", kind="ai", role="chair", model="local/s",
        capabilities={"synthesize"},
    )  # fmt: skip
    return RunSpec(
        app="generic",
        criteria=[
            Criterion(
                criterion_id="q1", title="Feasibility",
                scale=Scale(kind="ordinal", min=1, max=4, step=1),
            )
        ],
        participants=[*panel, synth],
        protocol=protocol,
        policy="generic",
        budget=Budget(**budget),
    )  # fmt: skip


SEQUENCE = ProtocolSpec(
    name="sequence",
    params={"phases": [{"name": "independent"}, {"name": "synthesize"}]},
)
INDEPENDENT = ProtocolSpec(name="independent")


class GatedLLM:
    """Wraps a ScriptedLLM and holds matching requests until ``gate`` is set."""

    def __init__(self, inner: ScriptedLLM, block: Callable[[LLMRequest], bool]) -> None:
        self.inner = inner
        self.block = block
        self.gate = asyncio.Event()
        self.waiting = 0

    def capabilities(self, model: str) -> ModelInfo:
        return self.inner.capabilities(model)

    async def generate(
        self, req: LLMRequest, *, on_token: TokenCallback | None = None
    ) -> LLMResult:
        if self.block(req):
            self.waiting += 1
            await self.gate.wait()
        return await self.inner.generate(req, on_token=on_token)


async def until(predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


@dataclass
class Harness:
    store: Store
    sources: SourceService
    events: EventService
    tokens: TokenHub
    svc: RunService
    source_id: str

    async def close(self) -> None:
        await self.svc.close()
        await self.sources.close()
        await self.store.close()


async def open_harness(
    db: Path, llm: LLMGateway, *, tools: ToolRegistry | None = None, ingest: bool = True
) -> Harness:
    store = await Store.open(db)
    sources = SourceService(store, parse_fn=parse)
    source_id = ""
    if ingest:
        source_id = (await sources.ingest_file(FIXTURE)).source_id

    async def spans_for(ids: list[str]) -> list[Span]:
        return [s for i in ids for s in await sources.spans(i)]

    async def ingest_text(text: str, title: str) -> list[Span]:
        row = await sources.ingest_text(text, title=title, kind="transcript")
        return await sources.spans(row.source_id)

    events = EventService(store)
    tokens = TokenHub()
    svc = RunService(
        store, llm=llm, policies={"generic": GenericPolicy()}, protocols=default_registry(),
        tools=tools or default_tool_registry(), events=events, tokens=tokens,
        spans_for=spans_for, ingest_text=ingest_text,
    )  # fmt: skip
    return Harness(store, sources, events, tokens, svc, source_id)


def with_source(spec: RunSpec, source_id: str) -> RunSpec:
    return spec.model_copy(update={"sources": [source_id]})


def scripted() -> ScriptedLLM:
    return ScriptedLLM(default=respond)


class Kit:
    """The harness helpers, handed to tests as the ``kit`` fixture."""

    open = staticmethod(open_harness)
    spec = staticmethod(make_spec)
    with_source = staticmethod(with_source)
    scripted = staticmethod(scripted)
    until = staticmethod(until)
    Gated = GatedLLM
    SEQUENCE = SEQUENCE
    INDEPENDENT = INDEPENDENT


@pytest.fixture
def kit() -> type[Kit]:
    return Kit
