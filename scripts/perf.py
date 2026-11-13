#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["nodejs-wheel==24.19.0"]
# ///
"""Measure bundle sizes, API latency, HTTP caching, and headless Chrome LCP/TTI per route."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import signal
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from nodejs_wheel import node

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "ui" / "dist"
ASSETS = DIST / "assets"
DEFAULT_SUBMISSION = "sub_bdc6f5035f4c4a06b827d5a9"
DEFAULT_JOB = "job_cce6f28d51a44686842d73a8"
DEFAULT_PROGRAM = "venuex27"

PROBE_JS = r"""
import { createRequire } from 'node:module';
const require = createRequire(process.env.PERF_UI_PKG);
const { chromium } = require('playwright');

const cfg = JSON.parse(process.env.PERF_CONFIG);
const INIT_SCRIPT = `(() => {
  window.__perf = { fcp: null, lcp: null, longTasks: [], pdfPaint: null };
  const obs = (type, fn) => {
    try {
      const po = new PerformanceObserver((l) => l.getEntries().forEach(fn));
      po.observe({ type, buffered: true });
    } catch {}
  };
  obs('paint', (e) => {
    if (e.name === 'first-contentful-paint') window.__perf.fcp = e.startTime;
  });
  obs('largest-contentful-paint', (e) => { window.__perf.lcp = e.startTime; });
  obs('longtask', (e) => {
    window.__perf.longTasks.push({ start: e.startTime, end: e.startTime + e.duration });
  });
  const checkPdf = () => {
    if (window.__perf.pdfPaint !== null) return;
    const c = document.querySelector('[data-page] canvas');
    if (c && c.width > 0 && c.height > 0) window.__perf.pdfPaint = performance.now();
  };
  const mo = new MutationObserver(checkPdf);
  document.addEventListener('DOMContentLoaded', () => {
    checkPdf();
    mo.observe(document.documentElement, { childList: true, subtree: true });
  });
})();`;

async function measurePage(context, baseUrl, route) {
  const page = await context.newPage();
  const requests = [];
  page.on('response', (res) => {
    if (res.url().startsWith(baseUrl)) requests.push({ path: res.url().slice(baseUrl.length) });
  });
  await page.goto(baseUrl + route.path, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.waitForFunction((expectPdf) => {
    // A skeleton in a tab nobody has opened (display: none) is not waiting on anything shown.
    if ([...document.querySelectorAll('.pn-skeleton')].some((e) => e.checkVisibility())) return false;
    if (!document.querySelector('main h1, [data-page], .desk')) return false;
    const c = document.querySelector('[data-page] canvas');
    return !expectPdf || Boolean(c && c.width > 0 && c.height > 0);
  }, route.expectPdf, { timeout: 25000 });
  const readyAt = await page.evaluate(() => performance.now());
  await page.waitForTimeout(550);
  const perf = await page.evaluate((ready) => {
    const p = window.__perf;
    const dcl = performance.getEntriesByType('navigation')[0]?.domContentLoadedEventEnd ?? 0;
    const fcp = p.fcp ?? dcl;
    const ends = p.longTasks.filter((t) => t.end > fcp).map((t) => t.end);
    const tti = Math.max(fcp, dcl, ready, ends.length ? Math.max(...ends) : 0);
    return { fcp, lcp: p.lcp ?? fcp, tti, pdfPaint: p.pdfPaint };
  }, readyAt);
  await page.close();
  const isJs = (r) => r.path.startsWith('/assets/') && /\.m?js(\?|$)/.test(r.path);
  return {
    name: route.name, path: route.path, cached: Boolean(route.cached),
    expectPdf: Boolean(route.expectPdf), fcp_ms: Math.round(perf.fcp),
    lcp_ms: Math.round(perf.lcp), tti_ms: Math.round(perf.tti),
    pdf_paint_ms: perf.pdfPaint !== null ? Math.round(perf.pdfPaint) : null,
    ships_pdf: requests.some((r) => /\/assets\/pdf[-.][^/]*\.m?js(\?|$)/.test(r.path)),
    js_chunks: requests.filter(isJs).length,
    api_calls: requests.filter((r) => r.path.startsWith('/api/')).length,
  };
}

const browser = await chromium.launch(
  cfg.chromePath ? { headless: true, executablePath: cfg.chromePath } : { headless: true },
);
const results = [];
try {
  for (const route of cfg.routes) {
    const context = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
    await context.addInitScript(INIT_SCRIPT);
    await context.addCookies([{
      name: 'protoneo_session', value: cfg.token,
      url: cfg.baseUrl, httpOnly: true, sameSite: 'Strict',
    }]);
    if (route.cached) await measurePage(context, cfg.baseUrl, { ...route, cached: false });
    results.push(await measurePage(context, cfg.baseUrl, route));
    await context.close();
  }
} finally { await browser.close(); }
process.stdout.write(JSON.stringify(results));
"""


def _gzip_kb(data: bytes) -> float:
    return round(len(gzip.compress(data, compresslevel=6)) / 1024.0, 2)


def _kb(size: int) -> float:
    return round(size / 1024.0, 2)


def measure_bundles() -> dict[str, Any]:
    if not ASSETS.is_dir():
        raise RuntimeError("ui/dist/assets is missing; run scripts/ui.py build first")
    js_files = sorted([*ASSETS.glob("*.js"), *ASSETS.glob("*.mjs")])
    css_files = sorted(ASSETS.glob("*.css"))
    entry = next((p for p in js_files if p.name.startswith("index-")), None)
    if entry is None:
        raise RuntimeError("entry chunk index-*.js not found in ui/dist/assets")
    entry_css = next((p for p in css_files if p.name.startswith("index-")), None)
    pdf_js = [p for p in js_files if p.name.startswith("pdf-") and p.suffix == ".js"]
    pdf_worker = [p for p in js_files if p.name.startswith("pdf.worker")]
    non_pdf = [p for p in js_files if p != entry and not p.name.startswith(("pdf-", "pdf.worker"))]
    biggest = max(non_pdf, key=lambda p: p.stat().st_size) if non_pdf else None
    eb, cb = entry.read_bytes(), (entry_css.read_bytes() if entry_css else b"")
    bb, pb = (biggest.read_bytes() if biggest else b""), (pdf_js[0].read_bytes() if pdf_js else b"")
    eb_low = eb.lower()
    bad_libs = ("katex", "shiki", "markdown-it", "markdownit")
    forbidden = [m for m in bad_libs if m.encode() in eb_low]
    return {
        "entry_js_name": entry.name, "entry_js_kb": _kb(len(eb)), "entry_js_gzip_kb": _gzip_kb(eb),
        "entry_css_kb": _kb(len(cb)), "entry_css_gzip_kb": _gzip_kb(cb) if cb else 0.0,
        "max_non_pdf_js_name": biggest.name if biggest else "",
        "max_non_pdf_js_kb": _kb(len(bb)), "max_non_pdf_js_gzip_kb": _gzip_kb(bb) if bb else 0.0,
        "pdf_js_kb": _kb(len(pb)), "pdf_js_gzip_kb": _gzip_kb(pb) if pb else 0.0,
        "pdf_worker_kb": _kb(pdf_worker[0].stat().st_size) if pdf_worker else 0.0,
        "pdf_isolated": bool(pdf_js) and b"pdf.worker" not in eb_low,
        "entry_forbidden": forbidden, "total_js_chunks": len(js_files),
        "total_css_kb": _kb(sum(p.stat().st_size for p in css_files)),
    }


def _snapshot_home(source_home: Path, target: Path) -> str:
    data_dir = target / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    src_db = source_home / "data" / "protoneo.db"
    if not src_db.exists():
        raise RuntimeError(f"no database at {src_db}")
    with sqlite3.connect(str(src_db)) as src_c, sqlite3.connect(str(data_dir / "protoneo.db")) as d:
        src_c.backup(d)
    for sub in ("artifacts", "batches", "sessions"):
        if (source_home / "data" / sub).exists():
            os.symlink(source_home / "data" / sub, data_dir / sub)
    for item in ("inputs", "lineups", "reports"):
        if (source_home / item).exists():
            os.symlink(source_home / item, target / item)
    for fname in ("settings.json", "token"):
        if (source_home / fname).is_file():
            shutil.copy2(source_home / fname, target / fname)
    tok = target / "token"
    if not tok.exists():
        tok.write_text("perf-benchmark-token-0123456789abcdef\n", encoding="utf-8")
    tok.chmod(0o600)
    return tok.read_text(encoding="utf-8").strip()


def _pick_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_ready(base_url: str, token: str, proc: subprocess.Popen[str]) -> None:
    deadline = time.monotonic() + 45.0
    headers = {"Authorization": f"Bearer {token}"}
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"protoneo serve exited ({proc.returncode}):\n{out}")
        try:
            req = urllib.request.Request(f"{base_url}/api/v1/health", headers=headers)
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.25)
    raise RuntimeError("timed out waiting for protoneo serve to become ready")


def _http_get(
    url: str, token: str, extra_headers: dict[str, str] | None = None
) -> tuple[int, dict[str, str], bytes, float]:
    headers = {"Authorization": f"Bearer {token}", "Accept-Encoding": "gzip"}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            raw = resp.read()
            ms = (time.perf_counter() - t0) * 1000.0
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, hdrs, raw, ms
    except urllib.error.HTTPError as err:
        ms = (time.perf_counter() - t0) * 1000.0
        hdrs = {k.lower(): v for k, v in err.headers.items()}
        return err.code, hdrs, err.read(), ms


def _decode_json(hdrs: dict[str, str], raw: bytes) -> Any:
    body = gzip.decompress(raw) if hdrs.get("content-encoding") == "gzip" else raw
    return json.loads(body.decode("utf-8"))


def _discover_targets(base_url: str, token: str, home: Path | None) -> dict[str, str]:
    jobs = _decode_json(*_http_get(f"{base_url}/api/v1/apps/review/jobs", token)[1:3])
    job = next((j for j in jobs if j["job_id"] == DEFAULT_JOB), jobs[0] if jobs else None)
    sources = _decode_json(*_http_get(f"{base_url}/api/v1/sources", token)[1:3]).get("items", [])
    sub_id = job["submission_id"] if job else DEFAULT_SUBMISSION
    if home is not None and (home / "data" / "protoneo.db").exists():
        with sqlite3.connect(str(home / "data" / "protoneo.db")) as conn:
            q = "SELECT submission_id FROM app_review_submissions WHERE submission_id = ?"
            row = conn.execute(q, (DEFAULT_SUBMISSION,)).fetchone()
            if row is not None:
                sub_id = str(row[0])
    src = ""
    if job and job.get("source_ids"):
        src = job["source_ids"][0]
    elif sources:
        src = sources[0]["source_id"]
    return {
        "program_id": job["program_id"] if job else DEFAULT_PROGRAM, "submission_id": sub_id,
        "job_id": job["job_id"] if job else "", "run_id": job["run_id"] if job else "",
        "source_id": src,
    }


def _probe_caching(base_url: str, token: str, entry_js_name: str, src_id: str) -> dict[str, Any]:
    _, asset_h, _, _ = _http_get(f"{base_url}/assets/{entry_js_name}", token)
    cc_asset = asset_h.get("cache-control", "")
    spans_url = f"{base_url}/api/v1/sources/{src_id}/spans"
    _, sp_h, _, _ = _http_get(spans_url, token)
    etag_json = sp_h.get("etag")
    st_json = _http_get(spans_url, token, {"If-None-Match": etag_json})[0] if etag_json else 0
    file_url = f"{base_url}/api/v1/sources/{src_id}/file"
    _, fl_h, _, _ = _http_get(file_url, token)
    etag_file = fl_h.get("etag")
    st_file = _http_get(file_url, token, {"If-None-Match": etag_file})[0] if etag_file else 0
    return {
        "immutable_assets": "immutable" in cc_asset and "31536000" in cc_asset,
        "asset_cache_control": cc_asset,
        "gzip_json": sp_h.get("content-encoding") == "gzip",
        "etag_json_304": st_json == 304,
        "etag_file_304": st_file == 304,
        "file_cache_control": fl_h.get("cache-control", ""),
    }


def measure_api_and_caching(
    base_url: str, token: str, entry_js_name: str, targets: dict[str, str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    src_id = targets["source_id"]
    caching = _probe_caching(base_url, token, entry_js_name, src_id)
    endpoints = [
        ("health", "/api/v1/health"), ("apps", "/api/v1/apps"),
        ("models", "/api/v1/models"), ("providers", "/api/v1/providers"),
        ("runs_list", "/api/v1/runs?limit=50"), ("sources_list", "/api/v1/sources"),
        ("queue_overview", "/api/v1/apps/review/queue/overview"),
        ("program_queue", f"/api/v1/apps/review/programs/{targets['program_id']}/queue"),
        ("jobs_list", "/api/v1/apps/review/jobs"),
        ("job_detail", f"/api/v1/apps/review/jobs/{targets['job_id']}"),
        ("run_detail", f"/api/v1/runs/{targets['run_id']}"),
        ("run_ledger", f"/api/v1/runs/{targets['run_id']}/ledger"),
        ("run_state", f"/api/v1/runs/{targets['run_id']}/state"),
        ("source_spans", f"/api/v1/sources/{src_id}/spans"),
        ("source_structure", f"/api/v1/sources/{src_id}/structure"),
    ]
    rows: list[dict[str, Any]] = []
    for name, path in endpoints:
        url = base_url + path
        _, _, _, cold_ms = _http_get(url, token)
        times: list[float] = []
        wire_len = raw_len = 0
        for _ in range(6):
            _, hdrs, wire, ms = _http_get(url, token)
            times.append(ms)
            wire_len = len(wire)
            is_gz = hdrs.get("content-encoding") == "gzip"
            raw_len = len(gzip.decompress(wire)) if is_gz else wire_len
        times.sort()
        rows.append({
            "name": name, "path": path, "cold_ms": round(cold_ms, 2),
            "p50_ms": round(statistics.median(times), 2),
            "p95_ms": round(times[max(0, int(len(times) * 0.95) - 1)], 2),
            "wire_kb": _kb(wire_len), "raw_kb": _kb(raw_len),
        })
    return caching, rows


def measure_routes(base_url: str, token: str, targets: dict[str, str]) -> list[dict[str, Any]]:
    sub_path = f"/review/submissions/{targets['submission_id']}"
    job_path = f"/review/jobs/{targets['job_id']}"
    routes = [
        {"name": "home", "path": "/", "expectPdf": False, "cached": False},
        {"name": "papers", "path": "/review", "expectPdf": False, "cached": False},
        {"name": "programs", "path": "/review/programs", "expectPdf": False, "cached": False},
        {"name": "runs", "path": "/runs", "expectPdf": False, "cached": False},
        {"name": "sources", "path": "/sources", "expectPdf": False, "cached": False},
        {"name": "settings", "path": "/settings", "expectPdf": False, "cached": False},
        {"name": "job_panel", "path": f"{job_path}?tab=panel", "expectPdf": False, "cached": False},
        {"name": "reading_cold", "path": sub_path, "expectPdf": True, "cached": False},
        {"name": "reading_cached", "path": sub_path, "expectPdf": True, "cached": True},
        {"name": "job_paper_cached", "path": job_path, "expectPdf": True, "cached": True},
    ]
    chrome = os.environ.get("PLAYWRIGHT_CHROME") or shutil.which("google-chrome") or ""
    cfg = {"baseUrl": base_url, "token": token, "chromePath": chrome, "routes": routes}
    env = {
        **os.environ,
        "PERF_UI_PKG": str(ROOT / "ui" / "package.json"),
        "PERF_CONFIG": json.dumps(cfg),
    }
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as tmp:
        tmp.write(PROBE_JS)
        script_path = Path(tmp.name)
    try:
        res = node(
            [str(script_path)], cwd=ROOT / "ui", env=env,
            capture_output=True, text=True, return_completed_process=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Playwright probe failed:\n{res.stderr}")
        parsed: list[dict[str, Any]] = json.loads(res.stdout)
        return parsed
    finally:
        script_path.unlink(missing_ok=True)


def check_budgets(report: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    b, c = report["bundles"], report["caching"]
    if b["entry_js_gzip_kb"] > 95.27:
        failures.append(f"entry JS gzip {b['entry_js_gzip_kb']} KB > 95.27 KB (+40 KB ceiling)")
    if b.get("entry_forbidden"):
        failures.append(f"entry chunk includes forbidden libs: {b['entry_forbidden']}")
    if b["max_non_pdf_js_gzip_kb"] > 28.0:
        failures.append(
            f"non-PDF chunk {b['max_non_pdf_js_name']} gzip "
            f"{b['max_non_pdf_js_gzip_kb']} KB > 28.0 KB"
        )
    if not b["pdf_isolated"]:
        failures.append("PDF engine is not isolated from entry bundle")
    if not c["immutable_assets"]:
        cc = c["asset_cache_control"]
        failures.append(f"hashed assets lack immutable Cache-Control ({cc!r})")
    if not c["gzip_json"]:
        failures.append("API JSON responses are not gzip-compressed")
    if not c["etag_json_304"]:
        failures.append("API GET JSON lacks ETag / 304 Not Modified")
    if not c["etag_file_304"]:
        failures.append("source file route lacks ETag / 304 Not Modified")
    limits = {
        "health": 30.0, "apps": 30.0, "runs_list": 50.0, "queue_overview": 80.0,
        "jobs_list": 80.0, "job_detail": 80.0, "run_ledger": 80.0, "source_spans": 80.0,
    }
    for row in report["api"]:
        if row["name"] in limits and row["p95_ms"] > limits[row["name"]]:
            failures.append(f"API {row['name']} p95 {row['p95_ms']} ms > {limits[row['name']]} ms")
    for r in report["routes"]:
        if not r["expectPdf"] and r["ships_pdf"]:
            failures.append(f"route {r['name']} ({r['path']}) shipped PDF engine")
        if not r["expectPdf"] and (r["tti_ms"] > 1500 or r["lcp_ms"] > 1500):
            failures.append(f"route {r['name']} LCP={r['lcp_ms']}ms TTI={r['tti_ms']}ms > 1500 ms")
        if r["cached"] and r["tti_ms"] > 1500:
            failures.append(f"cached {r['name']} TTI {r['tti_ms']} ms > 1500 ms (D-40)")
        if r["cached"] and (r["pdf_paint_ms"] is None or r["pdf_paint_ms"] > 1000):
            failures.append(f"cached {r['name']} PDF paint {r['pdf_paint_ms']} ms > 1000 ms (D-40)")
    return failures


def _print_summary(report: dict[str, Any], failures: list[str]) -> None:
    b, c = report["bundles"], report["caching"]
    print(f"Bundles: entry={b['entry_js_kb']}KB ({b['entry_js_gzip_kb']}KB gz), "
          f"max={b['max_non_pdf_js_name']} {b['max_non_pdf_js_kb']}KB "
          f"({b['max_non_pdf_js_gzip_kb']}KB gz)")
    print(f"Caching: immutable={c['immutable_assets']}, gzip={c['gzip_json']}, "
          f"etag_json={c['etag_json_304']}, etag_file={c['etag_file_304']}")
    print("\nAPI Latency:")
    for row in report["api"]:
        print(f"  {row['name']:17s} cold={row['cold_ms']:7.1f}ms p50={row['p50_ms']:6.2f}ms "
              f"p95={row['p95_ms']:6.2f}ms wire={row['wire_kb']:6.2f}KB "
              f"(raw={row['raw_kb']:6.2f}KB)")
    print("\nRoutes (1920x1080 Headless Chrome):")
    for r in report["routes"]:
        pm = r["pdf_paint_ms"]
        pdf_s = f"pdf={pm}ms" if pm is not None else f"ships_pdf={r['ships_pdf']}"
        print(f"  {r['name']:17s} FCP={r['fcp_ms']:4d}ms LCP={r['lcp_ms']:4d}ms "
              f"TTI={r['tti_ms']:4d}ms {pdf_s} js={r['js_chunks']} api={r['api_calls']}")
    msg = f"\nBUDGET FAILURES ({len(failures)}):" if failures else "\nALL BUDGETS PASSED"
    print(msg)
    for item in failures:
        print(f"  FAIL {item}")


def _measure_against(url: str, token: str, home: Path, bundles: dict[str, Any]) -> dict[str, Any]:
    base = url.rstrip("/")
    targets = _discover_targets(base, token, home)
    caching, api_rows = measure_api_and_caching(base, token, bundles["entry_js_name"], targets)
    routes = measure_routes(base, token, targets)
    return {"bundles": bundles, "caching": caching, "api": api_rows, "routes": routes}


def _run_with_server(args: argparse.Namespace, bundles: dict[str, Any]) -> dict[str, Any]:
    source_home = Path(args.home).expanduser().resolve()
    if args.url:
        token = args.token or (source_home / "token").read_text().strip()
        return _measure_against(args.url, token, source_home, bundles)
    port = _pick_port(args.port)
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="protoneo-perf-") as tmp:
        snap = Path(tmp)
        token = _snapshot_home(source_home, snap)
        env_file = Path(".env")
        env_args = ["--env-file", str(env_file)] if env_file.is_file() else []
        cmd = [
            "uv", "run", "--locked", *env_args, "protoneo", "serve",
            "--host", "127.0.0.1", "--port", str(port), "--data-root", str(snap),
        ]
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
        proc = subprocess.Popen(
            cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        try:
            _wait_ready(base_url, token, proc)
            return _measure_against(base_url, token, snap, bundles)
        finally:
            if proc.poll() is None:
                os.kill(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.kill(proc.pid, signal.SIGKILL)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Existing server base URL")
    parser.add_argument("--token", help="Bearer token when --url is used")
    default_home = str(Path.home() / ".protoneo")
    parser.add_argument("--home", default=default_home, help="Data directory to snapshot")
    parser.add_argument("--port", type=int, default=5024, help="Local port for spawned server")
    parser.add_argument("--build", action="store_true", help="Run UI build before measuring")
    parser.add_argument("--json", type=Path, help="Write JSON report to path")
    parser.add_argument("--no-fail", action="store_true", help="Exit 0 even on budget failures")
    args = parser.parse_args()

    if args.build or not ASSETS.is_dir():
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
        subprocess.run(
            ["uv", "run", "--locked", "scripts/ui.py", "build"], cwd=ROOT, check=True, env=env
        )

    bundles = measure_bundles()
    report = _run_with_server(args, bundles)
    failures = check_budgets(report)
    report["failures"] = failures
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    _print_summary(report, failures)
    return 0 if (not failures or args.no_fail) else 1


if __name__ == "__main__":
    sys.exit(main())
