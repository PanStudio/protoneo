// Grounding probe for scripts/grounding_eval.py. It runs the paper page's own
// TypeScript (the brief, the claims map, the table reader, the inline aids, the
// Ask leads and the quote placement on the PDF) over papers the driver fetched,
// and prints one JSON line per paper. A quote counts as located only when the
// page would paint its words: pdf.js reads the page's text as the browser does,
// and the page's own placement finds the quote there.
//
//   node grounding_eval.mjs eval  DIR   metrics, one line per DIR/*.json (+ .pdf)
//   node grounding_eval.mjs leads DIR   the questions the page suggests, per paper
import { readdir, readFile } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const [mode, dir] = process.argv.slice(2)
const UI = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'ui')
const inUi = (path) => pathToFileURL(join(UI, path)).href

const { createServer } = await import(inUi('node_modules/vite/dist/node/index.js'))
const pdfjs = await import(inUi('node_modules/pdfjs-dist/legacy/build/pdf.mjs'))
const server = await createServer({
  root: UI,
  configFile: false,
  logLevel: 'error',
  appType: 'custom',
  server: { middlewareMode: true, hmr: false, ws: false },
  optimizeDeps: { noDiscovery: true, include: [] },
})

const MODULES = {
  brief: '/src/apps/review/desk/brief.ts',
  claims: '/src/apps/review/desk/claimsMap.ts',
  objects: '/src/apps/review/desk/objectRead.ts',
  leads: '/src/apps/review/desk/askLeads.ts',
  probes: '/src/kernel/reading/leads.ts',
  peek: '/src/kernel/reading/peek.ts',
  quote: '/src/kernel/source/quote.ts',
  highlight: '/src/kernel/source/highlight.ts',
  adapters: '/src/kernel/source/adapters.ts',
}

const CLIP = 600
const clip = (text, n = CLIP) => (text && text.length > n ? `${text.slice(0, n - 1)}…` : (text ?? ''))
const NAMES = /([\p{Lu}][\p{L}'’-]+)(?:\s+et\s+al\.?|\s+(?:and|&)\s+[\p{Lu}][\p{L}'’-]+)\s*,?\s*$/u
const PAREN = /\(([A-Za-z][A-Za-z0-9-]{1,11})\)/g
const fold = (text) => text.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
const plainValue = (n) => n.replace(/,/g, '').replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '')

/** Schwartz–Hearst: the short form's letters in order in the long form, its first at a word's start. */
function initialsFit(short, long) {
  const s = short.replace(/s$/, '').toLowerCase().replace(/[^a-z0-9]/g, '')
  const l = long.toLowerCase()
  if (s.length < 2) return false
  let li = l.length - 1
  for (let si = s.length - 1; si >= 0; si--) {
    const c = s[si]
    while (li >= 0 && (l[li] !== c || (si === 0 && li > 0 && /[a-z0-9]/.test(l[li - 1])))) li--
    if (li < 0) return false
    li--
  }
  return true
}

/** The long form a parenthesised short form follows, when its words fit its letters. */
function definedBefore(text, at, short) {
  const letters = short.replace(/s$/, '').replace(/[^A-Za-z0-9]/g, '').length
  const words = text.slice(Math.max(0, at - 200), at).trim().split(/\s+/)
  const first = short[0].toLowerCase()
  for (let n = 1; n <= Math.min(words.length, letters + 5, 2 * letters); n++) {
    const long = words.slice(-n).join(' ')
    if (long[0]?.toLowerCase() === first && initialsFit(short, long)) return long
  }
  return null
}

/**
 * Numbers a sentence states, as values: decimals, ten and above, percentages and ratios; no
 * years or markers. `every` keeps small bare numbers too, for the evidence side. The parse
 * spaces a number's separators ("28 , 558", "16 . 1"); they are closed first.
 */
function stated(text, every = false) {
  const out = new Set()
  const plain = text
    .replace(/\[[^\]]*\]/g, ' ')
    .replace(/(\d) , (?=\d{3}\b)/g, '$1,')
    .replace(/(\d) \. (?=\d)/g, '$1.')
  for (const m of plain.matchAll(/\d[\d,]*(?:\.\d+)?/g)) {
    const before = plain.slice(0, m.index)
    const after = plain.slice(m.index + m[0].length)
    if (/[A-Za-z_.,]$/.test(before) || /(?:fig(?:ure)?s?|tables?|sec(?:tion)?s?|eq|§|p)\.?\s*\(?$/i.test(before)) continue
    const v = plainValue(m[0])
    if (/^(?:19|20)\d\d$/.test(v)) continue
    if (every || m[0].includes('.') || Number(v) >= 10 || /^\s?[%×x]/.test(after)) out.add(v)
  }
  return out
}

const CONTENT = /[a-z][a-z-]{3,}/g
const STOP = new Set(
  'this that with from which their there these those have been were also into than then such each more most other only over under while where when what about would could should because between paper authors'.split(' '),
)
const contentWords = (text) => new Set((fold(text).match(CONTENT) ?? []).filter((w) => !STOP.has(w)))

async function paperOf(name) {
  const paper = JSON.parse(await readFile(join(dir, name), 'utf8'))
  const pdfPath = join(dir, name.replace(/\.json$/, '.pdf'))
  paper.pdf = new Uint8Array(await readFile(pdfPath))
  return paper
}

async function evaluate(m, paper) {
  const sourceId = paper.source.source_id
  const info = m.adapters.toSourceInfo(paper.source)
  const spans = paper.spans.map(m.adapters.toSpan)
  const structure = m.adapters.toStructure(sourceId, paper.structure)
  const byId = new Map(spans.map((s) => [s.spanId, s]))
  const order = new Map(spans.map((s, i) => [s.spanId, i]))
  const pageOf = (id) => byId.get(id)?.locator.page ?? null
  const keys = new Map()
  const keyOf = (span) => keys.get(span.spanId) ?? keys.set(span.spanId, m.quote.quoteKey(span.text)).get(span.spanId)

  const doc = await pdfjs.getDocument({ data: paper.pdf, verbosity: 0, isEvalSupported: false, disableFontFace: true }).promise
  const proxies = new Map()
  const heights = new Map()
  for (let n = 1; n <= doc.numPages; n++) {
    const page = await doc.getPage(n)
    proxies.set(n, page)
    heights.set(n, page.getViewport({ scale: 1 }).height)
  }
  const boxes = new Map()
  for (const [page, list] of m.highlight.spanBoxes(spans, heights, m.adapters.bboxOrigin(info))) for (const box of list) boxes.set(box.spanId, { page, box })

  /** What a click on the citation does: paints the words (placed), shows the span alone (span), or finds no span. */
  async function ground(spanId, quote) {
    const span = spanId ? byId.get(spanId) : null
    if (!span) return { at: 'missing', inSpan: false }
    const inSpan = !!quote && m.quote.quoteIn(span.text, quote)
    const hit = boxes.get(spanId)
    const words = quote && hit ? await m.quote.quoteNear((n) => proxies.get(n), hit.page, quote, hit.box) : null
    return { at: words ? 'placed' : 'span', inSpan }
  }

  /** Where else in the paper a quote the cited span does not hold is, if anywhere. */
  function elsewhere(quote) {
    const q = m.quote.quotePieces(quote)
    for (const s of spans) if (m.quote.findPieces(keyOf(s), q)) return { spanId: s.spanId, page: s.locator.page ?? null, recall: 1 }
    const want = contentWords(quote)
    let best = { spanId: null, page: null, recall: 0 }
    for (const s of spans) {
      const have = contentWords(s.text)
      const recall = want.size ? [...want].filter((w) => have.has(w)).length / want.size : 0
      if (recall > best.recall) best = { spanId: s.spanId, page: s.locator.page ?? null, recall: Math.round(recall * 100) / 100 }
    }
    return best
  }

  const flags = []
  const flag = (kind, detail) => flags.push({ kind, ...detail })

  // The brief: lines shown, each grounded on the page, items dropped for a quote the paper does not hold,
  // and lines giving a figure the paper never states.
  const brief = m.brief.composeBrief(paper.analysis, order, spans)
  const lines = brief ? brief.sections.flatMap((s) => [...s.lead, ...s.more]) : []
  const briefOut = { shown: lines.length, dropped: brief?.dropped ?? 0, placed: 0, unstated: 0 }
  for (const l of lines) {
    const g = await ground(l.spanId, l.quote)
    if (g.at === 'placed') briefOut.placed += 1
    else flag('brief-unplaced', { head: l.head, spanId: l.spanId, page: l.page, quote: clip(l.quote), inSpan: g.inSpan, span: clip(byId.get(l.spanId)?.text) })
    if (!l.unstated.length) continue
    briefOut.unstated += 1
    flag('brief-unstated', { head: l.head, detail: l.detail, figures: l.unstated, page: l.page, quote: clip(l.quote) })
  }

  // The claims map: a claim is located when the paper holds its quote and the page paints it.
  const map = paper.claims
    ? m.claims.composeClaims({ aid: paper.claims, analysis: paper.analysis, order, pageOf, objects: structure.objects, spans, ledger: [], cruxes: [], sourceId })
    : null
  const all = map ? [...map.contributions, ...map.claims] : []
  const claimsOut = { total: all.length, held: 0, located: 0, unheld: 0, uncited: 0, unplaced: 0, support: map?.counts ?? null, backing: 0, backingPlaced: 0 }
  for (const c of all) {
    if (!c.spanId || !c.quote) {
      claimsOut.uncited += 1
      flag('claim-uncited', { label: c.label })
      continue
    }
    if (!c.held) {
      claimsOut.unheld += 1
      flag('claim-unheld', { label: c.label, spanId: c.spanId, page: c.page, quote: clip(c.quote), span: clip(byId.get(c.spanId)?.text), elsewhere: elsewhere(c.quote) })
      continue
    }
    claimsOut.held += 1
    const g = await ground(c.spanId, c.quote)
    if (g.at === 'placed') claimsOut.located += 1
    else {
      claimsOut.unplaced += 1
      flag('claim-unplaced', { label: c.label, spanId: c.spanId, page: c.page, quote: clip(c.quote), inSpan: g.inSpan, span: clip(byId.get(c.spanId)?.text) })
    }
    for (const b of c.backing) {
      if (!b.spanId || !b.quote || !b.held) continue
      claimsOut.backing += 1
      if ((await ground(b.spanId, b.quote)).at === 'placed') claimsOut.backingPlaced += 1
      else flag('backing-unplaced', { label: b.label, spanId: b.spanId, page: b.page, quote: clip(b.quote) })
    }
  }

  // The table reader: numbers the text cites with a table, found in a cell, worked out of two, or in none.
  const tablesOut = { tables: 0, read: 0, agree: 0, worked: 0, disagree: 0, unreadTables: 0, cantRead: 0 }
  const figuresOut = { figures: 0, read: 0, described: 0 }
  for (const o of structure.objects) {
    const r = m.objects.readObject(o, byId)
    if (o.kind !== 'table') {
      figuresOut.figures += 1
      figuresOut.read += r.read
      figuresOut.described += r.described
      continue
    }
    tablesOut.tables += 1
    const sentences = r.mentions.map((x) => ({ x, text: x.pieces.map((p) => (typeof p === 'string' ? p : p.text)).join('') }))
    if (!r.table?.numeric) {
      const cited = sentences.reduce((n, s) => n + stated(s.text).size, 0)
      if (cited) {
        tablesOut.unreadTables += 1
        tablesOut.cantRead += cited
        flag('table-unread', { label: o.label ?? `Table ${o.number ?? ''}`.trim(), page: o.page, cited, parsed: !!r.table, table: clip(byId.get(o.span_id)?.text, 900) })
      }
      continue
    }
    tablesOut.read += 1
    tablesOut.agree += r.quoted.length
    tablesOut.worked += r.worked.length
    tablesOut.disagree += r.absent.length
    for (const n of r.absent) {
      const s = sentences.find(({ x }) => x.pieces.includes(n))
      flag('table-disagree', {
        label: o.label ?? `Table ${o.number ?? ''}`.trim(),
        page: o.page,
        number: n.text,
        sentence: clip(s?.text ?? ''),
        spanId: s?.x.spanId ?? null,
        head: r.table.head,
        rows: r.table.rows.slice(0, 30),
        table: clip(byId.get(o.span_id)?.text, 1500),
      })
    }
  }

  // Inline aids: citation markers to reference entries, and defined terms to their definitions.
  const refSpans = new Set(structure.references.flatMap((r) => [r.span_id, ...(r.span_ids ?? [])]))
  const byNumber = new Map(structure.references.filter((r) => r.number != null).map((r) => [r.number, r]))
  const notation = paper.notation ?? []
  const glossary = paper.glossary ?? []
  const terms = m.peek.termsOf([...notation, ...glossary])
  const refsOut = { entries: structure.references.length, labelled: 0, misnumbered: 0, markers: 0, resolved: 0, unresolved: 0, named: 0, wrong: 0, shown: 0 }
  const refLines = m.peek.referenceLines(structure.references)
  // The number each entry is printed with: "[n]" just before its first words on the PDF page.
  const printed = new Map()
  for (const [n, proxy] of proxies) {
    const runs = (await proxy.getTextContent()).items.map((it) => it.str ?? '').join(' ')
    for (const hit of runs.matchAll(/\[(\d{1,3})\]\s*/g)) {
      const head = fold(m.peek.rejoinAccents(runs.slice(hit.index + hit[0].length, hit.index + hit[0].length + 120))).replace(/[^a-z0-9]/g, '').slice(0, 40)
      if (head.length >= 30 && !printed.has(head)) printed.set(head, { number: Number(hit[1]), page: n })
    }
  }
  for (const r of structure.references) {
    const head = fold(m.peek.rejoinAccents(r.text)).replace(/[^a-z0-9]/g, '').slice(0, 40)
    const label = printed.get(head)
    if (!label || r.number == null) continue
    refsOut.labelled += 1
    if (label.number !== r.number) {
      refsOut.misnumbered += 1
      flag('reference-misnumbered', { number: r.number, printed: label.number, page: label.page, entry: clip(r.text, 120) })
    }
  }
  const termsOut = { terms: terms.length, abbreviations: 0, fit: 0, wrong: 0, uses: 0, missed: 0 }
  const missed = new Map()
  const known = new Set(terms.map((t) => t.term.replace(/s$/, '')))
  for (const s of spans) {
    if (refSpans.has(s.spanId)) continue
    for (const f of m.peek.aidsIn(s.text, terms)) {
      if (!('numbers' in f)) {
        termsOut.uses += 1
        continue
      }
      refsOut.markers += 1
      const entries = f.numbers.map((n) => byNumber.get(n) ?? null)
      if (entries.every(Boolean)) refsOut.resolved += 1
      else {
        refsOut.unresolved += 1
        flag('marker-unresolved', { marker: s.text.slice(f.start, f.end), page: s.locator.page ?? null, context: clip(s.text.slice(Math.max(0, f.start - 80), f.end + 40), 200) })
      }
      const named = NAMES.exec(s.text.slice(Math.max(0, f.start - 80), f.start))
      if (!named || !entries.some(Boolean)) continue
      refsOut.named += 1
      const surname = fold(named[1])
      // What the reader is told: the slip names the mismatch only when it is sure.
      const told = m.peek.misnamed(m.peek.namedBefore(s.text.slice(0, f.start)), entries, refLines)
      if (told) refsOut.shown += 1
      if (!entries.some((e) => e && fold(m.peek.rejoinAccents(e.text)).includes(surname))) {
        refsOut.wrong += 1
        flag('marker-wrong', { marker: s.text.slice(f.start, f.end), name: named[1], page: s.locator.page ?? null, entries: entries.map((e) => (e ? clip(e.text, 160) : null)), shown: told ? told.leads.map((e) => e.number) : null })
      } else if (told) {
        flag('marker-told-wrongly', { marker: s.text.slice(f.start, f.end), name: told.name, page: s.locator.page ?? null })
      }
    }
    for (const p of s.text.matchAll(PAREN)) {
      const short = p[1]
      if ((short.match(/[A-Z]/g) ?? []).length < 2 || known.has(short.replace(/s$/, ''))) continue
      const long = definedBefore(s.text, p.index, short)
      if (long && long.toLowerCase() !== short.toLowerCase() && !missed.has(short)) missed.set(short, { short, long: clip(long, 120), page: s.locator.page ?? null })
    }
  }
  termsOut.missed = missed.size
  for (const x of missed.values()) flag('term-missed', x)
  for (const t of terms) {
    if (!/^[A-Z][A-Za-z0-9-]*[A-Z][A-Za-z0-9-]*s?$/.test(t.term) || t.kind === 'symbol') continue
    termsOut.abbreviations += 1
    if (initialsFit(t.term, t.meaning ?? '')) termsOut.fit += 1
    else {
      termsOut.wrong += 1
      flag('term-wrong', { term: t.term, meaning: clip(t.meaning, 160), kind: t.kind, quote: clip(t.citation?.quote, 200) })
    }
  }

  // Ask: each cited span exists, holds its quote, is painted on the page, and backs the paragraph's numbers.
  // A citation of the run's record names an event instead, which must hold the quote.
  const askOut = { exchanges: 0, paragraphs: 0, cites: 0, missing: 0, unheld: 0, placed: 0, numbersBacked: 0, numbersUnbacked: 0, thin: 0, recordCites: 0, recordHeld: 0 }
  for (const x of paper.exchanges ?? []) {
    if (x.status !== 'complete' || !x.answer) continue
    askOut.exchanges += 1
    for (const p of x.answer.paragraphs ?? []) {
      if (!p.citations?.length) continue
      askOut.paragraphs += 1
      const cited = []
      for (const c of p.citations) {
        if (c.event_id && !c.span_id) {
          askOut.recordCites += 1
          const said = paper.records?.[x.run_id]?.[c.event_id]
          if (said != null && m.quote.findPieces(m.quote.quoteKey(said), m.quote.quotePieces(c.quote))) {
            askOut.recordHeld += 1
            cited.push(`${c.quote} ${said}`)
          } else flag('ask-record-missing', { question: clip(x.question, 120), eventId: c.event_id, run: x.run_id ?? null, quote: clip(c.quote), event: clip(said) })
          continue
        }
        askOut.cites += 1
        const span = c.span_id ? byId.get(c.span_id) : null
        if (!span) {
          askOut.missing += 1
          flag('ask-missing', { question: clip(x.question, 120), spanId: c.span_id, quote: clip(c.quote) })
          continue
        }
        cited.push(`${c.quote} ${span.text}`)
        const g = await ground(c.span_id, c.quote)
        if (!g.inSpan && c.status !== 'verified') {
          askOut.unheld += 1
          flag('ask-unheld', { question: clip(x.question, 120), spanId: c.span_id, status: c.status, quote: clip(c.quote), span: clip(span.text) })
        } else if (g.at === 'placed') askOut.placed += 1
        else flag('ask-unplaced', { question: clip(x.question, 120), spanId: c.span_id, quote: clip(c.quote), inSpan: g.inSpan })
      }
      const evidence = cited.join(' ')
      const backed = stated(evidence, true)
      for (const v of stated(p.text)) {
        if (backed.has(v)) askOut.numbersBacked += 1
        else {
          askOut.numbersUnbacked += 1
          flag('ask-number', { question: clip(x.question, 120), number: v, paragraph: clip(p.text, 400) })
        }
      }
      const want = contentWords(p.text)
      const have = contentWords(evidence)
      const overlap = want.size ? [...want].filter((w) => have.has(w)).length / want.size : 1
      if (cited.length && overlap < 0.3) {
        askOut.thin += 1
        flag('ask-thin', { question: clip(x.question, 120), overlap: Math.round(overlap * 100) / 100, paragraph: clip(p.text, 400), quotes: p.citations.map((c) => clip(c.quote, 200)) })
      }
    }
  }

  await doc.destroy()
  return {
    sourceId,
    title: paper.source.title,
    pages: proxies.size,
    spans: spans.length,
    brief: briefOut,
    claims: claimsOut,
    tables: tablesOut,
    figures: figuresOut,
    references: refsOut,
    terms: termsOut,
    ask: askOut,
    flags,
  }
}

function leadsOf(m, paper) {
  const sourceId = paper.source.source_id
  const spans = paper.spans.map(m.adapters.toSpan)
  const byId = new Map(spans.map((s) => [s.spanId, s]))
  const order = new Map(spans.map((s, i) => [s.spanId, i]))
  const pageOf = (id) => byId.get(id)?.locator.page ?? null
  const structure = m.adapters.toStructure(sourceId, paper.structure)
  const map = paper.claims
    ? m.claims.composeClaims({ aid: paper.claims, analysis: paper.analysis, order, pageOf, objects: structure.objects, spans, ledger: [], cruxes: [], sourceId })
    : null
  const leads = [...m.leads.deskLeads({ map, cruxes: [], pageOf }), ...m.probes.probes('paper')]
  return { sourceId, leads: leads.map((l) => ({ title: l.title, question: l.question, span_ids: l.about?.spanIds ?? [], quote: l.about?.quote ?? null })) }
}

try {
  const m = Object.fromEntries(await Promise.all(Object.entries(MODULES).map(async ([k, path]) => [k, await server.ssrLoadModule(path)])))
  const names = (await readdir(dir)).filter((n) => n.endsWith('.json')).sort()
  for (const name of names) {
    const paper = await paperOf(name)
    const out = mode === 'leads' ? leadsOf(m, paper) : await evaluate(m, paper)
    process.stdout.write(`${JSON.stringify(out)}\n`)
  }
} finally {
  await server.close()
}
