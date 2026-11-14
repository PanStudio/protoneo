#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["nodejs-wheel==24.19.0"]
# ///
"""Measure how well the paper page grounds what it shows, on every parsed PDF in a store.

For each paper it fetches the source, spans, structure, analysis, claims aid,
definitions and stored Ask answers, then runs the page's own TypeScript over
them (``grounding_eval.mjs``) with pdf.js reading the PDF as the browser does:

* brief and claims map: lines and claims whose quote the paper holds and the
  page paints on the PDF (located), against those it cannot, and brief lines
  giving a figure the paper states nowhere (unstated);
* table reader: numbers the text cites with a table that a cell holds or two
  cells work out (agree), that no cell holds (disagree), or that sit with a
  table the reader cannot parse (can't read);
* inline aids: reference entries numbered as the PDF prints them, citation
  markers that name a reference entry, markers after an
  author name whose entry lacks that name (wrong, and how many of those the
  reference slip tells the reader of), acronyms whose definition
  does not fit their letters (wrong), and defined acronyms the list misses;
* Ask: every cited span exists, holds its quote and is painted on the page,
  every cited event of the run's record holds its quote, and every number an
  answer states is in what it cites.

Reads only, unless ``--ask N`` posts the page's first N suggested questions per
paper as new conversations on ``--ask-base``; point that at a scratch store.
``--flags`` writes every flagged item as Markdown for checking by hand.

  uv run --locked scripts/grounding_eval.py --base http://127.0.0.1:5002
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from nodejs_wheel import node

ROOT = Path(__file__).resolve().parents[1]
PROBE = Path(__file__).with_name("grounding_eval.mjs")


class Api:
    def __init__(self, base: str, token: str) -> None:
        self.base = base.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}"}

    def _open(self, path: str, query: dict[str, Any] | None, body: Any = None) -> Any:
        url = self.base + path + ("?" + urllib.parse.urlencode(query) if query else "")
        data = None if body is None else json.dumps(body).encode()
        headers = dict(self.headers) | ({"Content-Type": "application/json"} if data else {})
        request = urllib.request.Request(url, data=data, headers=headers)
        return urllib.request.urlopen(request, timeout=600)

    def get(self, path: str, **query: Any) -> Any:
        with self._open(path, query or None) as response:
            return json.load(response)

    def get_or_none(self, path: str, **query: Any) -> Any:
        try:
            return self.get(path, **query)
        except urllib.error.HTTPError as error:
            if error.code in (404, 409, 501):
                return None
            raise

    def raw(self, path: str) -> bytes:
        with self._open(path, None) as response:
            data: bytes = response.read()
            return data

    def post(self, path: str, body: Any) -> Any:
        with self._open(path, None, body) as response:
            return json.load(response)

    def stream(self, path: str, body: Any) -> None:
        """Posts and reads the event stream to its end; the answer is read back once saved."""
        with self._open(path, None, body) as response:
            for _ in response:
                pass


def _cursor_pages(api: Api, path: str, **query: Any) -> list[Any]:
    items: list[Any] = []
    cursor = None
    while True:
        page = api.get(path, **query, **({"cursor": cursor} if cursor else {}))
        items.extend(page["items"])
        cursor = page.get("next_cursor")
        if not cursor:
            return items


def _offset_pages(api: Api, path: str, key: str, **query: Any) -> list[Any] | None:
    items: list[Any] = []
    offset: int | None = 0
    while offset is not None:
        page = api.get_or_none(path, **query, offset=offset, limit=100)
        if page is None:
            return None
        items.extend(page[key])
        offset = page.get("next_offset")
    return items


def _papers(api: Api, wanted: list[str]) -> list[dict[str, Any]]:
    rows = _cursor_pages(api, "/api/v1/sources", limit=200)
    return [
        r
        for r in rows
        if r.get("mime") == "application/pdf"
        and r.get("status") == "ready"
        and (not wanted or r["source_id"] in wanted)
    ]


def _exchanges(api: Api, source_id: str) -> list[Any]:
    out: list[Any] = []
    for c in _cursor_pages(api, f"/api/v1/sources/{source_id}/conversations", limit=100):
        exchanges = api.get(f"/api/v1/conversations/{c['conversation_id']}")["exchanges"]
        out.extend({**x, "run_id": c.get("run_id")} for x in exchanges)
    return out


def _records(api: Api, exchanges: list[Any]) -> dict[str, dict[str, str]]:
    """The text of each event that an answer cites from its run's record."""
    runs = {x["run_id"] for x in exchanges if x.get("run_id")}
    return {
        run: {e["event_id"]: e["text"] for e in _cursor_pages(api, f"/api/v1/runs/{run}/ledger")}
        for run in sorted(runs)
    }


def fetch(api: Api, source: dict[str, Any], into: Path) -> None:
    sid = source["source_id"]
    claims = _offset_pages(api, f"/api/v1/apps/review/sources/{sid}/aids/claims", "claims")
    analysis = api.get_or_none(f"/api/v1/apps/review/sources/{sid}/analysis")
    bundle = {
        "source": source,
        "spans": _cursor_pages(api, f"/api/v1/sources/{sid}/spans", limit=500),
        "structure": api.get(f"/api/v1/sources/{sid}/structure"),
        "analysis": analysis,
        "claims": None
        if claims is None
        else {"claims": claims, "limitations": [], "status": "done", "next_offset": None},
        "notation": _offset_pages(api, f"/api/v1/sources/{sid}/aids", "notation", kind="notation"),
        "glossary": _offset_pages(api, f"/api/v1/sources/{sid}/aids", "glossary", kind="glossary"),
        "exchanges": _exchanges(api, sid),
    }
    bundle["records"] = _records(api, bundle["exchanges"])
    (into / f"{sid}.json").write_text(json.dumps(bundle))
    (into / f"{sid}.pdf").write_bytes(api.raw(f"/api/v1/sources/{sid}/file"))


def probe(mode: str, into: Path) -> list[dict[str, Any]]:
    res = node(
        [str(PROBE), mode, str(into)],
        cwd=ROOT / "ui",
        capture_output=True,
        text=True,
        return_completed_process=True,
    )
    if res.returncode != 0:
        sys.exit(f"grounding probe failed:\n{res.stderr[-4000:]}")
    return [json.loads(line) for line in res.stdout.splitlines() if line.strip()]


def ask(api: Api, into: Path, n: int) -> None:
    for paper in probe("leads", into):
        for lead in paper["leads"][:n]:
            sid = paper["sourceId"]
            made = api.post(
                f"/api/v1/sources/{sid}/conversations",
                {"run_id": None, "title": f"eval: {lead['title']}"[:120]},
            )
            body = {"question": lead["question"], "span_ids": lead["span_ids"]}
            body["quote"] = lead["quote"]
            print(f"  asking {sid[-6:]}: {lead['title'][:70]}", file=sys.stderr)
            api.stream(f"/api/v1/conversations/{made['conversation_id']}/exchanges", body)


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.0f}%" if whole else "–"


def _name(title: str) -> str:
    head = title.split(":")[0].strip()
    return head if len(head) <= 22 else head[:21] + "…"


COLUMNS = (
    ("Paper", 22),
    ("Claims located", 15),
    ("Brief placed", 13),
    ("Unstated", 8),
    ("Tables ok/dis/cant", 18),
    ("Ref numbers", 12),
    ("Markers ok/unres/wrong (told)", 29),
    ("Terms ok/wrong/miss", 19),
    ("Ask cites placed", 16),
    ("Ask record", 10),
    ("Ask nums", 9),
)


def _row(r: dict[str, Any]) -> list[str]:
    c, b, t, f, a = r["claims"], r["brief"], r["tables"], r["references"], r["ask"]
    terms = r["terms"]
    return [
        _name(r["title"]),
        f"{c['located']}/{c['total']} {_pct(c['located'], c['total'])}",
        f"{b['placed']}/{b['shown']} (−{b['dropped']})",
        f"{b.get('unstated', 0)}",
        f"{t['agree'] + t['worked']}/{t['disagree']}/{t['cantRead']}",
        f"{f.get('labelled', 0) - f.get('misnumbered', 0)}/{f.get('labelled', 0)}",
        f"{f['resolved']}/{f['unresolved']}/{f['wrong']} ({f.get('shown', 0)})",
        f"{terms['fit']}/{terms['wrong']}/{terms['missed']}",
        f"{a['placed']}/{a['cites']} {_pct(a['placed'], a['cites'])}",
        f"{a.get('recordHeld', 0)}/{a.get('recordCites', 0)}",
        f"{a['numbersBacked']}/{a['numbersBacked'] + a['numbersUnbacked']}",
    ]


def _total(results: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "All papers"}
    for part in ("claims", "brief", "tables", "figures", "references", "terms", "ask"):
        keys = {k for r in results for k, v in r[part].items() if isinstance(v, int)}
        out[part] = {k: sum(r[part].get(k, 0) for r in results) for k in keys}
    return out


def table(results: list[dict[str, Any]]) -> str:
    rows = [_row(r) for r in results]
    rows.append(_row(_total(results)))
    head = [name for name, _ in COLUMNS]
    widths = [max(w, *(len(r[i]) for r in rows)) for i, (_, w) in enumerate(COLUMNS)]
    line = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True))  # noqa: E731
    out = [line(head), line(["-" * w for w in widths])]
    out += [line(r) for r in rows[:-1]]
    out += [line(["-" * w for w in widths]), line(rows[-1])]
    return "\n".join(out)


def flags_markdown(results: list[dict[str, Any]]) -> str:
    out = ["# Grounding flags", ""]
    for r in results:
        out += [f"## {r['title']}", f"`{r['sourceId']}`", ""]
        for kind in sorted({f["kind"] for f in r["flags"]}):
            items = [f for f in r["flags"] if f["kind"] == kind]
            out += [f"### {kind} ({len(items)})", ""]
            for f in items:
                detail = {k: v for k, v in f.items() if k != "kind"}
                out += ["```json", json.dumps(detail, indent=1, ensure_ascii=False), "```", ""]
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--base", default="http://127.0.0.1:5002")
    parser.add_argument("--token-file", default=str(Path.home() / ".protoneo" / "token"))
    parser.add_argument("--source", action="append", default=[], help="Only these source ids")
    parser.add_argument("--ask", type=int, default=0, help="Post N suggested questions per paper")
    parser.add_argument("--ask-base", help="Where --ask posts and reads answers (default --base)")
    parser.add_argument("--ask-token-file", help="Token for --ask-base (default --token-file)")
    parser.add_argument("--json", type=Path, help="Write full results here")
    parser.add_argument("--flags", type=Path, help="Write every flagged item here as Markdown")
    parser.add_argument("--keep", type=Path, help="Keep the fetched papers in this directory")
    args = parser.parse_args()

    api = Api(args.base, Path(args.token_file).read_text().strip())
    ask_api = api
    if args.ask_base:
        token = Path(args.ask_token_file or args.token_file).read_text().strip()
        ask_api = Api(args.ask_base, token)
    scratch = os.environ.get("TMPDIR")
    into = (args.keep or Path(tempfile.mkdtemp(prefix="grounding-", dir=scratch))).resolve()
    into.mkdir(parents=True, exist_ok=True)
    try:
        papers = _papers(api, args.source)
        for source in papers:
            print(f"fetching {source['source_id']} {source['title'][:60]}", file=sys.stderr)
            fetch(api, source, into)
        if args.ask:
            ask(ask_api, into, args.ask)
        if ask_api is not api or args.ask:
            for source in papers:
                bundle = into / f"{source['source_id']}.json"
                data = json.loads(bundle.read_text())
                data["exchanges"] = _exchanges(ask_api, source["source_id"])
                data["records"] = _records(ask_api, data["exchanges"])
                bundle.write_text(json.dumps(data))
        results = probe("eval", into)
    finally:
        if not args.keep:
            shutil.rmtree(into, ignore_errors=True)

    print(table(results))
    totals = _total(results)
    claims, tables = totals["claims"], totals["tables"]
    print(
        f"\nclaims located {claims['located']}/{claims['total']} "
        f"({_pct(claims['located'], claims['total'])}); unheld {claims['unheld']}, "
        f"held but not painted {claims['unplaced']}; backing quotes painted "
        f"{claims['backingPlaced']}/{claims['backing']}"
    )
    print(
        f"tables: {tables['read']}/{tables['tables']} read; agree {tables['agree']} "
        f"(+{tables['worked']} worked), disagree {tables['disagree']}, "
        f"can't read {tables['cantRead']} in {tables['unreadTables']} tables"
    )
    if args.json:
        args.json.write_text(json.dumps(results, indent=1, ensure_ascii=False))
    if args.flags:
        args.flags.write_text(flags_markdown(results))


if __name__ == "__main__":
    main()
