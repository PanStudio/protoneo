// The paper's brief: five minutes on what it claims to contribute, how, what
// it found and what it admits, composed from the paper analysis. Each line is
// a machine's reading resting on one quote the paper was checked to hold; a
// line whose quote it does not hold is left out and counted, never shown.
import type { AnalysisNode, PaperAnalysis } from './layers'
import { paperNumbers, unstated, type PaperNumbers } from './stated'

export type BriefPart = 'claims' | 'method' | 'results' | 'limits'

export interface BriefLine {
  nodeId: string
  /** The analysis's headline for the item. */
  head: string
  /** What it says in full; null when that only repeats the headline. */
  detail: string | null
  spanId: string
  quote: string
  page: number | null
  /** What a result was measured against, from the method that produced it, where the line does not name it. */
  versus: string | null
  /** Figures it gives that the paper does not state. */
  unstated: string[]
}

export interface BriefSection {
  id: BriefPart
  title: string
  /** The lines that make the five minutes, in the paper's order. */
  lead: BriefLine[]
  /** The rest, in the paper's order, for a reader who wants them. */
  more: BriefLine[]
}

export interface Brief {
  sections: BriefSection[]
  /** Items the analysis found whose quote the paper does not hold. */
  dropped: number
  minutes: number
}

const PARTS: readonly { id: BriefPart; type: AnalysisNode['type']; title: string; keep: number }[] = [
  { id: 'claims', type: 'contribution', title: 'What it claims to contribute', keep: 6 },
  { id: 'method', type: 'method', title: 'How', keep: 4 },
  { id: 'results', type: 'result', title: 'What it found', keep: 5 },
  { id: 'limits', type: 'limitation', title: 'What it admits', keep: 6 },
]

const WORDS_PER_MINUTE = 200
const DIGIT = /\d/

const wordsOf = (text: string) => new Set(text.toLowerCase().match(/[a-z0-9]+/g) ?? [])
/** One headline repeats another when every word of the shorter, three at least, is in the longer. */
function echoes(a: ReadonlySet<string>, b: ReadonlySet<string>): boolean {
  const [small, big] = a.size <= b.size ? [a, b] : [b, a]
  return small.size >= 3 && [...small].every((w) => big.has(w))
}

function line(n: AnalysisNode, versus: string | null, paper: PaperNumbers | null): BriefLine | null {
  const cite = n.verified ? n.citations.find((c) => c.verification === 'verified' && c.span_id) : undefined
  if (!cite) return null
  const head = n.label.trim()
  const detail = n.detail.trim()
  const same = !detail || detail.toLowerCase().replace(/\W+/g, '') === head.toLowerCase().replace(/\W+/g, '')
  // "OpenMPI (host-driven)" is named "OpenMPI", and not at all where the line already does.
  const name = versus?.split(' (')[0]?.trim() || null
  const named = !!name && `${head} ${detail}`.toLowerCase().includes(name.toLowerCase())
  const gaps = paper ? unstated(`${head}. ${detail}`, paper, cite.span_id, cite.quote) : []
  return { nodeId: n.node_id, head, detail: same ? null : detail, spanId: cite.span_id, quote: cite.quote, page: n.page ?? null, versus: named ? null : name, unstated: gaps }
}

/** Composes the brief; `order` places a span in the paper's reading order, and the paper's `spans` check each line's figures. */
export function composeBrief(
  analysis: PaperAnalysis | null,
  order: ReadonlyMap<string, number>,
  spans: readonly { spanId: string; text: string }[] = [],
): Brief | null {
  if (analysis?.status !== 'done') return null
  const paper = spans.length ? paperNumbers(spans) : null
  const byId = new Map(analysis.nodes.map((n) => [n.node_id, n]))
  const degree = new Map<string, number>()
  for (const e of analysis.edges) for (const id of [e.source, e.target]) degree.set(id, (degree.get(id) ?? 0) + 1)
  const supports = new Set(analysis.edges.filter((e) => e.type === 'supports').map((e) => e.source))
  const against = (id: string) => {
    const base = analysis.edges.find((c) => c.type === 'compared_to' && c.source === id)
    return (base && byId.get(base.target)?.label) || null
  }
  // What a result is measured against: its own comparison, else that of what produced it.
  const versus = (resultId: string): string | null => {
    const own = against(resultId)
    if (own) return own
    for (const p of analysis.edges) if (p.type === 'produces' && p.target === resultId && against(p.source)) return against(p.source)
    return null
  }
  const at = (l: BriefLine) => order.get(l.spanId) ?? Number.MAX_SAFE_INTEGER
  const weight = (n: AnalysisNode) =>
    n.type === 'result' ? (supports.has(n.node_id) ? 4 : 0) + (DIGIT.test(n.label + n.detail) ? 2 : 0) + (degree.get(n.node_id) ?? 0) / 10 : (degree.get(n.node_id) ?? 0)

  let dropped = 0
  let words = 0
  const sections: BriefSection[] = []
  // A method the paper also names as a contribution is said once, where it is claimed.
  const said: ReadonlySet<string>[] = []
  for (const part of PARTS) {
    const nodes = analysis.nodes.filter((n) => n.type === part.type)
    const lines: { line: BriefLine; weight: number }[] = []
    for (const n of nodes) {
      const l = line(n, part.id === 'results' ? versus(n.node_id) : null, paper)
      if (!l) dropped++
      else if (!said.some((w) => echoes(w, wordsOf(l.head)))) lines.push({ line: l, weight: weight(n) })
    }
    for (const { line: l } of lines) said.push(wordsOf(l.head))
    if (!lines.length) continue
    const ranked = [...lines].sort((a, b) => b.weight - a.weight || at(a.line) - at(b.line))
    const keep = new Set(ranked.slice(0, part.keep).map((r) => r.line.nodeId))
    const inOrder = lines.map((r) => r.line).sort((a, b) => at(a) - at(b))
    const lead = inOrder.filter((l) => keep.has(l.nodeId))
    for (const l of lead) words += `${l.head} ${l.detail ?? ''}`.split(/\s+/).length
    sections.push({ id: part.id, title: part.title, lead, more: inOrder.filter((l) => !keep.has(l.nodeId)) })
  }
  if (!sections.length) return null
  return { sections, dropped, minutes: Math.max(1, Math.round(words / WORDS_PER_MINUTE)) }
}

/** Text cut where it carries a number, so figures can be set apart: "18.9–21.8 µs", "3.4×", "98%". */
export function numberRuns(text: string): { text: string; number: boolean }[] {
  const out: { text: string; number: boolean }[] = []
  const re = /\d[\d.,]*(?:\s?[–-]\s?\d[\d.,]*)?(?:\s?(?:×|%|µs|ms|ns|KiB|MiB|GiB|KB|MB|GB|B\b|s\b))?/g
  let last = 0
  for (const m of text.matchAll(re)) {
    if (m.index > last) out.push({ text: text.slice(last, m.index), number: false })
    out.push({ text: m[0], number: true })
    last = m.index + m[0].length
  }
  if (last < text.length) out.push({ text: text.slice(last), number: false })
  return out
}

const titleWords = (title: string) =>
  new Set(title.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 2).map((w) => w.replace(/(?<=\p{L}{3})(?:es|s)$/u, '')))

/**
 * The PDF's own title when the paper was submitted under another: most of
 * their words differ. One reworded ("Index" for "Indexes") is the same title;
 * a file name is no title at all.
 */
export function retitledAs(submitted: string | null | undefined, pdf: string | null | undefined): string | null {
  const own = pdf?.trim()
  if (!submitted?.trim() || !own || /\.pdf$/i.test(own)) return null
  const a = titleWords(submitted)
  const b = titleWords(own)
  if (a.size < 3 || b.size < 3) return null
  const shared = [...a].filter((w) => b.has(w)).length
  return shared / (a.size + b.size - shared) < 0.6 ? own : null
}

/** Where the paper prints its title: the first span on its first page that opens with the title's words. */
export function titleSpanOf<S extends { text: string; locator: { page?: number | null } }>(spans: readonly S[], title: string): S | null {
  const words = (t: string) => t.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  const head = words(title).slice(0, 4).join(' ')
  return spans.find((s) => (s.locator.page ?? 1) === 1 && words(s.text).join(' ').includes(head)) ?? null
}
