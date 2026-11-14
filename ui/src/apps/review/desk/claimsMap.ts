// The claims map: every claim and contribution the paper makes, the results it
// offers for each (with the figures and tables that show them), what narrows
// it, and what the panel said of it. How well a claim is supported is read off
// the paper's own evidence only; the panel's view sits beside it, never in it.
// The links are a machine's extraction, so a claim with nothing behind it reads
// "No result was found behind it", not "the paper has none", and points to the
// passage that states its own number again, where the paper may measure it.
import type { components } from '../../../kernel/api/schema'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { ObjectEntry, Span } from '../../../kernel/source/adapters'
import { isPassageEvent, spanCitations, type AnalysisNode, type DeskCrux, type PaperAnalysis } from './layers'

export type ClaimsAid = components['schemas']['ClaimEvidencePage']

export type Support = 'held' | 'thin' | 'open'
export const SUPPORT: Record<Support, string> = { held: 'Well supported', thin: 'Thin', open: 'Unsupported' }

export interface Shown {
  label: string
  kind: ObjectEntry['kind']
  spanId: string
  page: number | null
}

export interface Backing {
  nodeId: string
  type: AnalysisNode['type']
  label: string
  detail: string
  spanId: string | null
  quote: string | null
  page: number | null
  section: string | null
  /** The paper holds its quote. */
  held: boolean
  /** Figures and tables its passage shows or points to. */
  shown: Shown[]
  /** The claim it stands behind this one through, when it does not directly. */
  via: string | null
  /** Not linked by the analysis: found by the quantity it shares with the claim, such as "3×". */
  match: string | null
}

/** A passage that states a claim's own quantity again on its subject: found by the two, not linked. */
export interface Echo {
  spanId: string
  page: number | null
  quantity: string
  /** The sentence that states it, as the paper has it. */
  quote: string
  shown: Shown[]
}

export interface Said {
  event: LedgerEntry
  spanId: string
  quote: string | null
  page: number | null
  stance: 'strength' | 'weakness' | null
}

export interface MapClaim {
  nodeId: string
  type: 'contribution' | 'claim'
  label: string
  detail: string
  spanId: string | null
  quote: string | null
  page: number | null
  section: string | null
  /** The paper holds its own quote. */
  held: boolean
  /** Results behind it, the paper-held ones first. */
  backing: Backing[]
  /** Figures and tables its own passage points to. */
  shown: Shown[]
  /** Other claims behind it, or that a design makes good, which are not results themselves. */
  claims: number
  limits: Backing[]
  /** Its numbers that no quote behind it holds. */
  missing: string[]
  /** With no result behind it, where the paper states its quantity again. */
  echo: Echo | null
  said: Said[]
  cruxes: DeskCrux[]
  support: Support
  why: string
}

export interface ClaimsMap {
  contributions: MapClaim[]
  claims: MapClaim[]
  counts: Record<Support, number>
  caveats: string[]
}

export interface ClaimInputs {
  aid: ClaimsAid
  analysis: PaperAnalysis | null
  order: ReadonlyMap<string, number>
  pageOf: (spanId: string) => number | null
  objects: readonly ObjectEntry[]
  /** The paper's passages, for finding a claim's number again; none, and nothing is looked for. */
  spans?: readonly Span[]
  /** The section a passage sits in, by the outline; without it, the analysis's own word. */
  sectionOf?: (spanId: string) => string | null
  ledger: readonly LedgerEntry[]
  cruxes: readonly DeskCrux[]
  sourceId: string
}

const NUMBER = /\d[\d,]*(?:\.\d+)?/g
const QUANTITY = /(\d[\d,]*(?:\.\d+)?)\s*(×|x(?![a-z])|%|[nµμum]s\b|s\b|[kmgt]i?b\b|b\b)/gi
const UNIT: Record<string, string> = { x: '×', μs: 'µs', us: 'µs' }
/** Text as the PDF spells it ("2 . 7 ×") read as written ("2.7×"). */
export const unspaced = (text: string) => text.replace(/(\d) ?\. ?(?=\d)/g, '$1.').replace(/(\d) ([×%]|[µμ] ?s\b)/g, '$1$2').replace(/([µμ]) s\b/g, '$1s')
/** "1,024" and "1024.0" are one value. */
export const value = (n: string) => n.replace(/,/g, '').replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '')
const values = (text: string) => new Set((unspaced(text).match(NUMBER) ?? []).map(value))
const WORDS = ['two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']
const W = WORDS.join('|')
const FACTOR = new RegExp(`\\bfactor of (${W})(?:\\s*(?:to|-|–|or|and)\\s*(${W}))?\\b|\\b(${W})[- ](?:fold|times)\\b`, 'gi')
/** "A factor of four to eleven" and "three-fold" give 4, 11 and 3 as ratios; a number word elsewhere is not one. */
const factors = (text: string) =>
  new Set([...text.matchAll(FACTOR)].flatMap((m) => m.slice(1).flatMap((w) => (w ? [String(WORDS.indexOf(w.toLowerCase()) + 2)] : []))))
const MEASURE = /(\d[\d,]*(?:\.\d+)?)\s?([%×]|[a-zµμ]+)?/gi
const places = (v: string) => v.split('.')[1]?.length ?? 0
/** "55%" for 55.1% and "7.3" for 7.27: a number given to fewer places than one in the evidence, in the same unit, rounds from it. */
function rounds(figure: string, evidence: string): boolean {
  const [[, n, u = ''] = []] = unspaced(figure).matchAll(MEASURE)
  if (!n) return false
  const v = value(n)
  return [...unspaced(evidence).matchAll(MEASURE)].some(
    ([, e, eu = '']) => places(value(e!)) > places(v) && Math.abs(+value(e!) - +v) <= 10 ** -places(v) / 2 + 1e-9 && (!u || !eu || u.toLowerCase() === eu.toLowerCase()),
  )
}
/** Numbers with their unit, the only ones distinctive enough to match a claim to a result by. */
const quantities = (text: string) =>
  new Set([...unspaced(text).matchAll(QUANTITY)].map(([, n, u]) => `${value(n!)}${UNIT[u!.toLowerCase()] ?? u!.toLowerCase()}`))
/** Words long enough to name what a sentence is about. */
const words = (text: string) => new Set(text.toLowerCase().match(/[a-z][a-z-]{4,}/g) ?? [])
const meets = <T>(a: Set<T>, b: Set<T>) => [...a].find((x) => b.has(x)) ?? null
/** "600ns" as one writes it, "600 ns"; "3×" and "5%" stay closed. */
export const spoken = (q: string) => q.replace(/^([\d.]+)([a-zµ])/i, '$1 $2')
/** A passage's sentences, split at a stop before a capital, so "Fig. 2" and "2.5×" stay whole. */
const sentences = (text: string) => text.split(/(?<=[.!?])\s+(?=[A-Z(])/).map((x) => x.trim())
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/** Each object under every span that shows it, captions it or points to it; and, apart, under every span that names it. */
function objectIndex(objects: readonly ObjectEntry[]): [Map<string, Shown[]>, Map<string, Shown[]>] {
  const at = new Map<string, Shown[]>()
  const named = new Map<string, Shown[]>()
  for (const o of objects) {
    const spanId = o.span_id ?? o.caption_span_id
    if (!spanId || o.kind === 'equation') continue
    const shown = { label: o.label, kind: o.kind, spanId, page: o.page ?? null }
    for (const id of new Set([spanId, ...o.caption_span_ids, ...o.mentions])) at.set(id, [...(at.get(id) ?? []), shown])
    for (const id of o.mentions) named.set(id, [...(named.get(id) ?? []), shown])
  }
  return [at, named]
}

/**
 * The objects a passage takes as its subject ("Fig. 4 compares…", "In Figure 2, …", "The top panel of Fig. 8…"),
 * whose result the next passage often reads off; "as shown in Table VI" only points, and is left out.
 */
function introduced(text: string, named: readonly Shown[]): Shown[] {
  const opens = sentences(text)
  return named.filter((s) => {
    const n = /\S+$/.exec(s.label)?.[0]
    const kind = s.kind === 'table' ? 'tables?|tab\\.' : 'fig(?:ure)?s?\\.?'
    const lead = new RegExp(`^(?:in |the \\w+ (?:panel|half|row|column|part)s? of )?(?:${kind})\\s*${n}(?![\\w.])`, 'i')
    return !!n && /^\w+$/.test(n) && !/ on page \d+$/.test(s.label) && opens.some((x) => lead.test(x))
  })
}

export function composeClaims(input: ClaimInputs): ClaimsMap {
  const nodes = new Map((input.analysis?.nodes ?? []).map((n) => [n.node_id, n]))
  const edges = input.analysis?.edges ?? []
  const [objects, named] = objectIndex(input.objects)
  const at = new Map((input.spans ?? []).map((s, i) => [s.spanId, i]))
  /** The passage just before one, in its section where the outline is known. */
  const before = (spanId: string) => {
    const prev = input.spans?.[(at.get(spanId) ?? 0) - 1]
    return prev && (!input.sectionOf || input.sectionOf(prev.spanId) === input.sectionOf(spanId)) ? prev : null
  }
  const into = (id: string, type: string) => edges.filter((e) => e.target === id && e.type === type).map((e) => e.source)
  const outOf = (id: string, type: string) => edges.filter((e) => e.source === id && e.type === type).map((e) => e.target)
  const position = (spanId: string | null) => (spanId ? (input.order.get(spanId) ?? Infinity) : Infinity)
  const sectionAt = (spanId: string | null, said: string | null | undefined) =>
    input.sectionOf ? (spanId ? input.sectionOf(spanId) : null) : (said ?? null)

  function backing(id: string, via: string | null, match: string | null = null): Backing | null {
    const n = nodes.get(id)
    if (!n) return null
    const cite = n.citations.find((c) => c.verification === 'verified' && c.span_id) ?? n.citations.find((c) => c.span_id)
    const spanId = cite?.span_id ?? null
    const shown = new Map<string, Shown>()
    for (const c of n.citations) for (const s of objects.get(c.span_id) ?? []) shown.set(s.label, s)
    // A result with no object of its own reads off the one the passage before it introduces.
    if (!shown.size && spanId) {
      const prev = before(spanId)
      for (const s of prev ? introduced(prev.text, named.get(prev.spanId) ?? []) : []) shown.set(s.label, s)
    }
    return {
      nodeId: n.node_id,
      type: n.type,
      label: n.label.trim(),
      detail: n.detail.trim(),
      spanId,
      quote: cite?.quote ?? null,
      page: n.page ?? (spanId ? input.pageOf(spanId) : null),
      section: sectionAt(spanId, n.section),
      held: n.verified && cite?.verification === 'verified',
      shown: [...shown.values()],
      via,
      match,
    }
  }

  /**
   * The passage that best states one of a claim's quantities again on its subject, outside the claim's own:
   * the most subject words shared, at least two where the claim has them, a later page before the same one.
   */
  function echoOf(own: Set<string>, about: Set<string>, mine: Set<string>, page: number | null): Echo | null {
    if (!own.size || !input.spans?.length) return null
    const need = Math.min(2, about.size)
    let best: { span: Span; quantity: string; rank: number } | null = null
    for (const span of input.spans) {
      const quantity = mine.has(span.spanId) ? null : meets(own, quantities(span.text))
      if (!quantity) continue
      const score = [...words(span.text)].filter((w) => about.has(w)).length
      const rank = score + (page === null || (span.locator.page ?? 0) > page ? 100 : 0)
      if (score >= need && rank > (best?.rank ?? -1)) best = { span, quantity, rank }
    }
    if (!best) return null
    const { span, quantity } = best
    const quote = sentences(span.text).find((x) => quantities(x).has(quantity)) ?? span.text.trim()
    return { spanId: span.spanId, page: span.locator.page ?? null, quantity, quote, shown: objects.get(span.spanId) ?? [] }
  }

  /** Results straight behind a node: those that support it and, for a design, those it produces. */
  const results = (id: string) => [...into(id, 'supports'), ...outOf(id, 'produces')].filter((r) => nodes.get(r)?.type === 'result')

  function claim(entry: ClaimsAid['claims'][number]): MapClaim | null {
    const c = entry.claim
    const node = nodes.get(c.node_id)
    if (c.type !== 'claim' && c.type !== 'contribution') return null
    const cite = c.citations.find((x) => x.status === 'verified') ?? c.citations[0]
    const behind = into(c.node_id, 'supports').filter((id) => nodes.get(id)?.type !== 'result')
    // Some extractions link a design forward, to the claims it makes good, and give it a method of its own name.
    const design = c.type === 'contribution'
    const ahead = design ? outOf(c.node_id, 'supports').filter((id) => nodes.get(id)?.type === 'claim') : []
    const twins = design ? [...nodes.values()].filter((n) => n.type === 'method' && same(n.label, c.label)).map((n) => n.node_id) : []
    const seen = new Set<string>()
    const rows: Backing[] = []
    const add = (id: string, via: string | null, match: string | null = null) => {
      if (seen.has(id)) return
      seen.add(id)
      const b = backing(id, via, match)
      if (b) rows.push(b)
    }
    for (const id of [c.node_id, ...twins]) for (const r of results(id)) add(r, null)
    for (const id of [...behind, ...ahead]) for (const r of results(id)) add(r, nodes.get(id)?.label.trim() ?? null)
    // A result the analysis left unlinked still counts when it has the claim's own quantity and subject.
    const own = quantities(`${c.label} ${c.citations.map((x) => x.quote).join(' ')}`)
    const about = words(c.label)
    if (own.size)
      for (const r of nodes.values()) {
        if (r.type !== 'result' || seen.has(r.node_id) || !meets(about, words(r.label))) continue
        const shared = meets(own, quantities(`${r.label} ${r.citations.map((x) => x.quote).join(' ')}`))
        if (shared) add(r.node_id, null, shared)
      }
    rows.sort((a, b) => Number(b.held) - Number(a.held) || position(a.spanId) - position(b.spanId))

    // A limitation may be linked either way, and to a design's method of the same name.
    const bounds = [c.node_id, ...twins].flatMap((id) => [...into(id, 'limits'), ...outOf(id, 'limits')])
    const limits = [...new Set(bounds)]
      .filter((id) => nodes.get(id)?.type === 'limitation')
      .flatMap((id) => backing(id, null) ?? [])
      .sort((a, b) => position(a.spanId) - position(b.spanId))
    const echo = rows.length ? null : echoOf(own, about, new Set(c.citations.flatMap((x) => (x.span_id ? [x.span_id] : []))), node?.page ?? null)
    const proof = new Set(rows.filter((r) => r.held && r.quote).flatMap((r) => [...values(r.quote!)]))
    // Its own quotes count too where a number rounds from one: the server compares exact values only.
    const evidence = [...c.citations.map((x) => x.quote), ...rows.flatMap((r) => (r.held && r.quote ? [r.quote] : []))].join('\n')
    const ratios = factors(evidence)
    const missing = c.unsupported_numbers.filter((n) => {
      const vs = [...values(n)]
      return !vs.every((v) => proof.has(v)) && !rounds(n, evidence) && !(/×\s*$/.test(n) && vs.every((v) => ratios.has(v)))
    })

    const spans = new Set([...c.citations.flatMap((x) => (x.span_id ? [x.span_id] : [])), ...rows.flatMap((r) => (r.spanId ? [r.spanId] : []))])
    const said: Said[] = []
    for (const event of input.ledger) {
      if (!isPassageEvent(event) || event.valid === false) continue
      const hit = spanCitations(event, input.sourceId).find((x) => spans.has(x.spanId))
      if (!hit) continue
      const stance = event.tags.includes('strength') ? 'strength' : event.tags.includes('weakness') ? 'weakness' : null
      said.push({ event, spanId: hit.spanId, quote: hit.quote || null, page: input.pageOf(hit.spanId), stance })
    }
    const cruxes = input.cruxes.filter((x) => x.spanIds.some((id) => spans.has(id)))

    const held = c.verification === 'verified'
    const found = rows.filter((r) => r.held)
    const pointed = new Map(c.citations.flatMap((x) => (x.span_id ? (objects.get(x.span_id) ?? []) : [])).map((o) => [o.label, o]))
    const figures = [...new Set([...found.flatMap((r) => r.shown.map((s) => s.label)), ...pointed.keys()])]
    const [grading, graded] = grade(held, found.length, figures, behind.length + ahead.length, missing, design)
    // A claim's own quantity said again later in the paper is something behind it, if no result.
    const support: Support = grading === 'open' && held && echo ? 'thin' : grading
    const why = echo ? `${graded} Its ${spoken(echo.quantity)} recurs${echo.page !== null ? ` on p. ${echo.page}` : ' later'}.` : graded
    return {
      nodeId: c.node_id,
      type: c.type,
      label: c.label.trim(),
      detail: c.detail.trim(),
      spanId: cite?.span_id ?? null,
      quote: cite?.quote ?? null,
      page: node?.page ?? (cite?.span_id ? input.pageOf(cite.span_id) : null),
      section: sectionAt(cite?.span_id ?? null, node?.section),
      held,
      backing: rows,
      shown: [...pointed.values()],
      claims: behind.length + ahead.length,
      limits,
      missing,
      echo,
      said,
      cruxes,
      support,
      why,
    }
  }

  const all = input.aid.claims.flatMap((e) => claim(e) ?? []).sort((a, b) => position(a.spanId) - position(b.spanId))
  const counts: Record<Support, number> = { held: 0, thin: 0, open: 0 }
  for (const c of all) counts[c.support] += 1
  return {
    contributions: all.filter((c) => c.type === 'contribution'),
    claims: all.filter((c) => c.type === 'claim'),
    counts,
    caveats: input.aid.limitations,
  }
}

const same = (a: string, b: string) => a.toLowerCase().replace(/\W+/g, ' ').trim() === b.toLowerCase().replace(/\W+/g, ' ').trim()

const listed = (xs: string[]) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs.at(-1)}`)

/** Labels as a reader names them: "Fig. 4, Fig. 6, Table VII" reads "Figs. 4 and 6, Table VII". */
export function named(labels: string[]): string {
  const kinds = new Map<string, string[]>()
  const unnumbered: string[] = []
  for (const label of labels) {
    // An object the paper leaves unnumbered is labelled by its page, which a sentence says as "a table on p. 6".
    const loose = /^(\w+) on page (\d+)$/.exec(label)
    if (loose) {
      unnumbered.push(`a ${loose[1]!.toLowerCase()} on p. ${loose[2]}`)
      continue
    }
    const m = /^(.*\S)\s+(\S+)$/.exec(label)
    const [kind, n] = m ? [m[1]!, m[2]!] : [label, '']
    kinds.set(kind, [...(kinds.get(kind) ?? []), n])
  }
  const parts = [...kinds].map(([kind, ns]) =>
    ns.length === 1 || ns.includes('')
      ? ns.map((n) => (n ? `${kind} ${n}` : kind)).join(', ')
      : `${kind.endsWith('.') ? `${kind.slice(0, -1)}s.` : `${kind}s`} ${listed(ns.sort((a, b) => rank(a) - rank(b) || 0))}`,
  ).concat(unnumbered)
  return parts.some((p) => p.includes(' and ')) ? parts.join(', ') : listed(parts)
}

const ROMAN: Record<string, number> = { I: 1, V: 5, X: 10, L: 50, C: 100 }
/** Where a figure or table number falls in the paper: 4, 4a and IV alike. */
function rank(n: string): number {
  const arabic = /^\d+/.exec(n)
  if (arabic) return +arabic[0]
  const digits = [...n.toUpperCase()].map((c) => ROMAN[c] ?? NaN)
  const value = digits.reduce((sum, d, i) => sum + (d < (digits[i + 1] ?? 0) ? -d : d), 0)
  return Number.isNaN(value) ? Infinity : value
}

/** A design is held by its own words in the paper, so with no result behind it it is thin, not unsupported. */
function grade(held: boolean, results: number, figures: string[], claims: number, missing: string[], design = false): [Support, string] {
  const shown = figures.length ? `, shown in ${named(figures.slice(0, 3))}` : ''
  if (!held) return ['open', 'The paper does not hold its own quote.']
  if (!results && figures.length) return ['thin', `It points to ${named(figures.slice(0, 3))}, but no result was linked.`]
  if (!results && claims) return ['thin', claims === 1 ? 'Only another claim stands behind it, no result.' : `Only ${claims} other claims stand behind it, no result.`]
  if (!results && design) return ['thin', 'The paper describes it, but no result was linked to it.']
  if (!results) return ['open', 'No result was found behind it.']
  if (missing.length) return ['thin', `${listed(missing)} ${missing.length === 1 ? 'is' : 'are'} in no quote behind it.`]
  if (results >= 2 || figures.length) return ['held', `${plural(results, 'result')}${shown}.`]
  return ['thin', 'One result, in no figure or table.']
}
