"""Live: the reader role answers questions about a real source over the lineup gateway.

Works on a copy of the real store (SQLite backup API) under a temp directory,
so the real record never changes. Takes the latest completed ``review`` run and
its first source, then asks one question bound to the run record and one
anchored to a caption. Each answer must finish complete, with every paragraph
cited and at least one citation verified. Prints time to the first delta and
to done, attempts and grounding, which are the numbers the reading room needs.
"""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

import pytest

from protoneo.core.reading import ReaderDone, ReaderError, ReaderExchange
from protoneo.core.spec import RunSpec
from protoneo.llm.gateway_litellm import LiteLLMGateway
from protoneo.llm.lineup import Lineup
from protoneo.probes.reader import Reader
from protoneo.sources.service import SourceService
from protoneo.store import Store

REAL_DB = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser() / "data/protoneo.db"


def _copy_store(dest: Path) -> Path:
    if not REAL_DB.is_file():
        pytest.skip(f"no store at {REAL_DB}")
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / "protoneo.db"
    src = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


async def _latest_run(store: Store) -> tuple[str, str]:
    """(run_id, source_id) of the latest completed review run."""
    rows = await store.db.fetchall(
        "SELECT run_id, spec FROM runs WHERE app = 'review' AND status = 'completed' "
        "ORDER BY finished_at DESC LIMIT 1"
    )
    if not rows:
        pytest.skip("no completed review run in the store")
    spec = RunSpec.model_validate_json(rows[0]["spec"])
    if not spec.sources:
        pytest.skip("the latest review run read no source")
    return str(rows[0]["run_id"]), spec.sources[0]


async def _ask(
    reader: Reader, cid: str, question: str, span_ids: list[str]
) -> tuple[ReaderExchange, float | None, float]:
    started = time.monotonic()
    first: float | None = None
    session = await reader.ask(cid, question, span_ids, None)
    async for event in session.events():
        if event.event == "delta" and first is None:
            first = time.monotonic() - started
        if isinstance(event, ReaderError):
            pytest.fail(f"reader error: {event.detail}")
        if isinstance(event, ReaderDone):
            return event.exchange, first, time.monotonic() - started
    pytest.fail("the stream ended without a done event")


def _report(label: str, exchange: ReaderExchange, first: float | None, total: float) -> None:
    answer = exchange.answer
    assert answer is not None
    cites = [c for p in answer.paragraphs for c in p.citations]
    verified = sum(c.status == "verified" for c in cites)
    print(f"\n{label}: first delta {first or 0:.1f}s | done {total:.1f}s | attempts "
          f"{answer.attempts} | grounded {answer.grounded} | citations {verified}/{len(cites)} "
          f"verified | {exchange.prompt_tokens} prompt + {exchange.completion_tokens} completion "
          f"tokens | {exchange.model}")  # fmt: skip
    print(f"  coverage {answer.coverage} | source: {answer.source_coverage}")
    print(f"  record: {answer.record_coverage}")
    for paragraph in answer.paragraphs:
        flags = [c.status for c in paragraph.citations if c.status != "verified"]
        print(f"  > {paragraph.text[:240]} | unverified {flags} | "
              f"numbers {paragraph.unsupported_numbers}")  # fmt: skip
    assert exchange.status == "complete"
    assert answer.paragraphs and all(p.citations for p in answer.paragraphs)
    assert verified >= 1


async def test_reader_chat_live(tmp_path: Path) -> None:
    db = _copy_store(tmp_path / "data")
    store = await Store.open(db, artifact_root=tmp_path / "data" / "artifacts")
    lineup = Lineup.load(os.environ.get("PROTONEO_LINEUP", "lab-dev"))
    base, key = lineup.endpoint()
    gateway = LiteLLMGateway.for_openai_compatible(base, key, model_info=lineup.model_infos())
    await gateway.discover()
    sources = SourceService(store)
    reader = Reader(store, sources, gateway, lineup)
    try:
        run_id, source_id = await _latest_run(store)
        spans = await sources.spans(source_id)
        conversation = await reader.create(source_id, run_id, None)
        cid = conversation.conversation_id
        print(f"\nrun {run_id} | source {source_id} | {len(spans)} spans")

        question = "What is the main claim, and which point did the panel weigh most against it?"
        _report("record", *await _ask(reader, cid, question, []))

        caption = next((s for s in spans if s.kind == "caption"), None)
        if caption is not None:
            anchored = await _ask(reader, cid, "What does this show, and why does it matter?",
                                  [f"s:{caption.seq}"])  # fmt: skip
            _report(f"anchored s:{caption.seq}", *anchored)
    finally:
        await reader.close()
        await sources.close()
        await store.close()
