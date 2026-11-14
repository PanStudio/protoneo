// Headless Chrome probe for scripts/perf.py. Reads PERF_CONFIG (JSON) and prints one
// JSON array: per route paint timings, readiness, network idle, and the API calls made.
import { createRequire } from 'node:module';
const require = createRequire(process.env.PERF_UI_PKG);
const { chromium } = require('playwright');

const cfg = JSON.parse(process.env.PERF_CONFIG);
const IDLE_WINDOW_MS = 500;
const IDLE_CAP_MS = 15000;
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

function trackRequests(page, baseUrl) {
  const calls = [];
  const live = new Map();
  let lastChange = Date.now();
  const isApi = (req) => req.url().startsWith(baseUrl + '/api/') && req.resourceType() !== 'eventsource';
  page.on('request', (req) => {
    if (!isApi(req)) return;
    live.set(req, { path: req.url().slice(baseUrl.length), method: req.method(), wall: Date.now() });
    lastChange = Date.now();
  });
  const done = (req, failed) => {
    const entry = live.get(req);
    if (!entry) return;
    live.delete(req);
    lastChange = Date.now();
    const t = req.timing();
    const end = t.responseEnd > 0 ? t.startTime + t.responseEnd : Date.now();
    calls.push({ ...entry, start: t.startTime, end, ms: Math.max(0, end - t.startTime), failed });
  };
  page.on('requestfinished', (req) => done(req, false));
  page.on('requestfailed', (req) => done(req, true));
  return {
    calls,
    async idle() {
      const cap = Date.now() + IDLE_CAP_MS;
      while (Date.now() < cap) {
        if (live.size === 0 && Date.now() - lastChange >= IDLE_WINDOW_MS) return true;
        await new Promise((r) => setTimeout(r, 50));
      }
      return false;
    },
  };
}

function summarize(calls, origin, idleAt) {
  const before = calls.filter((c) => c.wall <= idleAt);
  const counts = new Map();
  for (const c of before) counts.set(c.path, (counts.get(c.path) ?? 0) + 1);
  const dups = [...counts.entries()].filter(([, n]) => n > 1).map(([path, n]) => ({ path, n }));
  const lastEnd = before.length ? Math.max(...before.map((c) => c.end)) : origin;
  return {
    api_calls: before.length,
    netidle_ms: Math.round(lastEnd - origin),
    dup_calls: dups,
    slowest: [...before].sort((a, b) => b.ms - a.ms).slice(0, 5)
      .map((c) => ({ path: c.path, ms: Math.round(c.ms) })),
    calls: before.map((c) => ({
      path: c.path, method: c.method, at: Math.round(c.start - origin), ms: Math.round(c.ms),
    })),
  };
}

async function measurePage(context, baseUrl, route, watchPolls = true) {
  const page = await context.newPage();
  const assets = [];
  page.on('response', (res) => {
    if (res.url().startsWith(baseUrl + '/assets/')) assets.push(res.url().slice(baseUrl.length));
  });
  const tracker = trackRequests(page, baseUrl);
  await page.goto(baseUrl + route.path, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.waitForFunction((expectPdf) => {
    // A skeleton in a tab nobody has opened (display: none) is not waiting on anything shown.
    if ([...document.querySelectorAll('.pn-skeleton')].some(e => e.checkVisibility())) return false;
    if (!document.querySelector('main h1, [data-page], .desk')) return false;
    const c = document.querySelector('[data-page] canvas');
    return !expectPdf || Boolean(c && c.width > 0 && c.height > 0);
  }, route.expectPdf, { timeout: 25000 });
  const readyAt = await page.evaluate(() => performance.now());
  const reachedIdle = await tracker.idle();
  const idleAt = Date.now();
  const perf = await page.evaluate((ready) => {
    const p = window.__perf;
    const dcl = performance.getEntriesByType('navigation')[0]?.domContentLoadedEventEnd ?? 0;
    const fcp = p.fcp ?? dcl;
    const ends = p.longTasks.filter((t) => t.end > fcp).map((t) => t.end);
    const tti = Math.max(fcp, dcl, ready, ends.length ? Math.max(...ends) : 0);
    return { fcp, lcp: p.lcp ?? fcp, tti, pdfPaint: p.pdfPaint, origin: performance.timeOrigin };
  }, readyAt);
  // Calls in the next few seconds of a settled page are polling.
  if (watchPolls) await page.waitForTimeout(cfg.pollWindowMs ?? 3000);
  await page.close();
  const summary = summarize(tracker.calls, perf.origin, idleAt);
  const isJs = (p) => /\.m?js(\?|$)/.test(p);
  return {
    name: route.name, path: route.path, cached: Boolean(route.cached),
    expectPdf: Boolean(route.expectPdf), fcp_ms: Math.round(perf.fcp),
    lcp_ms: Math.round(perf.lcp), tti_ms: Math.round(perf.tti),
    pdf_paint_ms: perf.pdfPaint !== null ? Math.round(perf.pdfPaint) : null,
    ships_pdf: assets.some((p) => /\/assets\/pdf[-.][^/]*\.m?js(\?|$)/.test(p)),
    js_chunks: assets.filter(isJs).length, reached_idle: reachedIdle, ...summary,
    poll_calls: tracker.calls.filter((c) => c.wall > idleAt).length,
  };
}

async function visit(browser, route, measure) {
  const context = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
  try {
    await context.addInitScript(INIT_SCRIPT);
    await context.addCookies([{
      name: 'protoneo_session', value: cfg.token,
      url: cfg.baseUrl, httpOnly: true, sameSite: 'Strict',
    }]);
    if (!measure) {
      await measurePage(context, cfg.baseUrl, route, false).catch(() => null);
      return null;
    }
    if (route.cached) await measurePage(context, cfg.baseUrl, { ...route, cached: false }, false);
    return await measurePage(context, cfg.baseUrl, route);
  } finally {
    await context.close();
  }
}

const browser = await chromium.launch(
  cfg.chromePath ? { headless: true, executablePath: cfg.chromePath } : { headless: true },
);
const results = [];
try {
  // Warm data: the server has answered every route once before anything is timed.
  if (cfg.warm) for (const route of cfg.routes) await visit(browser, route, false);
  for (const route of cfg.routes) results.push(await visit(browser, route, true));
} finally { await browser.close(); }
process.stdout.write(JSON.stringify(results));
