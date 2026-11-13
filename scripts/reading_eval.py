"""Evaluate a source-pinned local question set against the reading API.

Run with ``uv run --locked --env-file /path/to/.env python scripts/reading_eval.py
--cases /private/inputs/cases.json --base-url http://127.0.0.1:5023``.
``--in-process`` exercises the same routes without server startup or run recovery.
Cases and results stay outside the repository. Only new conversations are written.
``--repeats`` creates a fresh conversation for every case on every repetition.
Use server-side ``capture`` mode for live repeats, not a response-replay cache.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
from pydantic import ValidationError

from protoneo.api.factory import create_app
from protoneo.core.reading import (
    Conversation,
    ReaderDelta,
    ReaderDone,
    ReaderError,
    ReaderExchange,
    ReaderInfo,
    ReaderStreamEvent,
    ReaderUnstated,
)
from protoneo.core.spec import Span
from protoneo.eval.reading import (
    ReadingCase,
    ReadingDataset,
    ReadingSample,
    ReadingScore,
    ReadingSource,
    score_answer,
    summarize,
    summarize_by_case,
)
from protoneo.runtime.context import build_context


async def _json(client: httpx.AsyncClient, path: str, **kwargs: Any) -> Any:
    response = await client.request("POST" if "json" in kwargs else "GET", path, **kwargs)
    response.raise_for_status()
    return response.json()


async def _events(response: httpx.Response) -> AsyncIterator[ReaderStreamEvent]:
    data: list[str] = []
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
        elif not line and data:
            yield ReaderStreamEvent.model_validate_json("\n".join(data))
            data = []
    if data:
        yield ReaderStreamEvent.model_validate_json("\n".join(data))


async def _ask(
    client: httpx.AsyncClient, conversation_id: str, question: str
) -> tuple[ReaderExchange, float, float | None]:
    started = perf_counter()
    first_token = None
    final = None
    path = f"/api/v1/conversations/{conversation_id}/exchanges"
    async with client.stream("POST", path, json={"question": question}) as response:
        response.raise_for_status()
        if not response.headers.get("content-type", "").startswith("text/event-stream"):
            raise RuntimeError("the reader did not return an SSE stream")
        async for event in _events(response):
            item = event.root
            if (
                isinstance(item, (ReaderDelta, ReaderUnstated))
                and item.text
                and first_token is None
            ):
                first_token = (perf_counter() - started) * 1000
            elif isinstance(item, ReaderError):
                raise RuntimeError(f"reader stream failed: {item.detail}")
            elif isinstance(item, ReaderDone):
                if final is not None:
                    raise RuntimeError("reader stream emitted more than one final answer")
                final = item.exchange
    latency = (perf_counter() - started) * 1000
    if final is None or final.status != "complete" or final.answer is None:
        raise RuntimeError("reader stream ended without a complete final answer")
    saved = ReaderExchange.model_validate(await _json(client, f"{path}/{final.exchange_id}"))
    if saved != final:
        raise RuntimeError("the persisted answer differs from the final SSE event")
    return final, latency, first_token


def _sample(exchange: ReaderExchange, latency: float, first_token: float | None) -> ReadingSample:
    answer = exchange.answer
    if answer is None:
        raise ValueError("a completed exchange must carry an answer")
    return ReadingSample(
        text="\n\n".join(p.text for p in answer.paragraphs),
        citations=[c for p in answer.paragraphs for c in p.citations],
        paragraphs=answer.paragraphs,
        unstated=answer.unstated,
        source_coverage=answer.source_coverage,
        refused=answer.coverage == "not_stated",
        latency_ms=latency,
        first_token_ms=first_token,
        model=exchange.model,
        service_flags=["answer_not_grounded"] if not answer.grounded else [],
    )


async def _spans(client: httpx.AsyncClient, source: ReadingSource) -> list[Span]:
    row = await _json(client, f"/api/v1/sources/{source.source_id}")
    if row["status"] != "ready" or row["content_hash"] != source.source_hash:
        raise ValueError(
            f"source {source.source_id} is not ready or does not match its pinned content hash"
        )
    found: list[Span] = []
    offset = 0
    while True:
        page = await _json(
            client,
            f"/api/v1/sources/{source.source_id}/spans",
            params={"from": offset, "to": offset + 199},
        )
        spans = [Span.model_validate(s) for s in page["items"]]
        found.extend(spans)
        if len(spans) < 200:
            break
        offset += 200
    return found


async def _case_spans(client: httpx.AsyncClient, dataset: ReadingDataset) -> dict[str, list[Span]]:
    if len({c.case_id for c in dataset.cases}) != len(dataset.cases):
        raise ValueError("question case ids must be unique")
    cache: dict[tuple[str, str], list[Span]] = {}
    found = {}
    for case in dataset.cases:
        source = case.source or dataset
        key = (source.source_id, source.source_hash)
        if key not in cache:
            cache[key] = await _spans(client, source)
        known = {s.span_id for s in cache[key]}
        for group in case.required_span_groups:
            if not group or not set(group) <= known:
                raise ValueError(f"case {case.case_id} has an unknown expected span")
        found[case.case_id] = cache[key]
    return found


async def _case(
    client: httpx.AsyncClient,
    source: ReadingSource,
    case: ReadingCase,
    spans: list[Span],
    measure_first_token: bool,
) -> tuple[ReadingScore, dict[str, Any]]:
    started = perf_counter()
    details: dict[str, Any] = {
        "case": case.model_dump(),
        "source": source.model_dump(include={"source_id", "source_hash"}),
    }
    try:
        conversation = Conversation.model_validate(
            await _json(
                client,
                f"/api/v1/sources/{source.source_id}/conversations",
                json={"title": f"Grounding evaluation: {case.case_id}"},
            )
        )
        details["conversation_id"] = conversation.conversation_id
        exchange, latency, first_token = await _ask(
            client, conversation.conversation_id, case.question
        )
        sample = _sample(exchange, latency, first_token if measure_first_token else None)
        details["exchange"] = exchange.model_dump(mode="json")
    except (httpx.HTTPError, RuntimeError, ValidationError) as exc:
        sample = ReadingSample(
            text="",
            citations=[],
            refused=False,
            latency_ms=(perf_counter() - started) * 1000,
            first_token_ms=None,
            error=f"{type(exc).__name__}: {exc}",
        )
    details["sample"] = sample.model_dump(mode="json")
    score = score_answer(case, sample, spans)
    details["score"] = score.model_dump(mode="json")
    return score, details


async def evaluate_dataset(
    client: httpx.AsyncClient,
    dataset: ReadingDataset,
    *,
    measure_first_token: bool = True,
    repeats: int = 1,
) -> dict[str, Any]:
    if repeats < 1:
        raise ValueError("repeats must be positive")
    info = ReaderInfo.model_validate(await _json(client, "/api/v1/reader"))
    if not info.available:
        raise RuntimeError(f"reader unavailable: {info.detail}")
    spans = await _case_spans(client, dataset)
    scores, cases = [], []
    for repeat in range(1, repeats + 1):
        for case in dataset.cases:
            score, detail = await _case(
                client, case.source or dataset, case, spans[case.case_id], measure_first_token
            )
            detail["repeat"] = repeat
            scores.append(score)
            cases.append(detail)
            outcome = "pass" if score.passed else ", ".join(score.failures)
            print(f"{repeat}/{repeats} {case.case_id}: {outcome} ({score.latency_ms:.0f} ms)",
                  flush=True)  # fmt: skip
    return {
        "dataset": dataset.name,
        "source_id": dataset.source_id,
        "source_hash": dataset.source_hash,
        "repeats": repeats,
        "reader": info.model_dump(),
        "created_at": datetime.now(UTC).isoformat(),
        "summary": summarize(scores),
        "by_case": summarize_by_case(scores),
        "cases": cases,
        "first_token_measurement": (
            "First provisional paragraph delta or complete unstated sentence, possibly from "
            "a discarded repair attempt; not raw model-token timing."
            if measure_first_token
            else "Unavailable: ASGITransport buffers the response, so token timing is not measured."
        ),
    }


@asynccontextmanager
async def evaluation_client(
    home: Path, base_url: str, in_process: bool
) -> AsyncIterator[httpx.AsyncClient]:
    if not in_process:
        token = (home / "token").read_text().strip()
        async with httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=180,
        ) as client:
            yield client
        return
    ctx = await build_context(home, default_llm_cache="capture")
    try:
        app = create_app(ctx, [], legacy=False)
        # No lifespan: do not recover runs, resume queues or start app workers.
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:5023",
            headers={"Authorization": f"Bearer {app.state.token}"},
            timeout=180,
        ) as client:
            yield client
    finally:
        await ctx.close()


def _save(path: Path, result: dict[str, Any]) -> None:
    if path.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("real evaluation results must stay outside the repository")
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as output:
        json.dump(result, output, indent=2)
        output.write("\n")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:5023")
    parser.add_argument("--in-process", action="store_true")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    home = Path(os.environ.get("PROTONEO_HOME", "~/.protoneo")).expanduser()
    if args.cases.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("real question sets must stay outside the repository")
    dataset = ReadingDataset.model_validate_json(args.cases.read_text())
    async with evaluation_client(home, args.base_url, args.in_process) as client:
        result = await evaluate_dataset(
            client, dataset, measure_first_token=not args.in_process, repeats=args.repeats
        )
    result["transport"] = "in_process" if args.in_process else "http"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    output = args.output or home / "eval" / "reading" / f"{stamp}.json"
    _save(output, result)
    print(json.dumps(result["summary"], indent=2))
    print(f"Results: {output}")
    return int(result["summary"]["passed"] != result["summary"]["questions"])


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
