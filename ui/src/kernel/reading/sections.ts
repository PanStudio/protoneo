// The paper by its sections, for saying how much of it the reader has read. A
// span falls under the last heading before it in reading order. A section counts
// as read once the reader has spent about two-fifths of its reading time on it
// at 240 words a minute (a careful reviewer's skim of a familiar passage), and as
// skimmed when they only passed through.
import type { HeadingEntry, Span } from '../source/adapters'

export type ReadState = 'unread' | 'skimmed' | 'read'

export interface Section {
  spanId: string
  title: string
  depth: number
  page: number | null
  words: number
}

export interface Sections {
  list: Section[]
  /** Each span's section, by the heading's span id. */
  of: ReadonlyMap<string, string>
  /** Each span's word count. */
  words: ReadonlyMap<string, number>
}

export const WORDS_PER_SECOND = 4
/** Less time than this on a section is passing through it. */
export const GLANCE_S = 2
const READ_SHARE = 0.4

const wordCount = (text: string) => text.split(/\s+/).filter(Boolean).length

export function sectionsOf(outline: readonly HeadingEntry[], spans: readonly Span[]): Sections {
  const heads = new Map(outline.map((h) => [h.span_id, h]))
  const words = new Map<string, number>()
  const of = new Map<string, string>()
  const total = new Map<string, number>()
  let current = outline[0]?.span_id ?? null
  for (const span of [...spans].sort((a, b) => a.seq - b.seq)) {
    if (heads.has(span.spanId)) current = span.spanId
    const n = wordCount(span.text)
    words.set(span.spanId, n)
    if (!current) continue
    of.set(span.spanId, current)
    total.set(current, (total.get(current) ?? 0) + n)
  }
  const pageOf = new Map(spans.map((s) => [s.spanId, s.locator.page]))
  const list = outline.map((h) => ({ spanId: h.span_id, title: h.title, depth: h.depth, page: h.page ?? pageOf.get(h.span_id) ?? null, words: total.get(h.span_id) ?? 0 }))
  return { list, of, words }
}

export function stateOf(seconds: number, words: number): ReadState {
  if (seconds < GLANCE_S) return 'unread'
  return seconds >= Math.max(GLANCE_S, (READ_SHARE * words) / WORDS_PER_SECOND) ? 'read' : 'skimmed'
}

/** A second of reading shared among the sections in view, by how many of their words are on screen. */
export function shareOf(seen: readonly string[], sections: Sections): Map<string, number> {
  const by = new Map<string, number>()
  let all = 0
  for (const spanId of seen) {
    const section = sections.of.get(spanId)
    const n = sections.words.get(spanId) ?? 0
    if (!section || !n) continue
    by.set(section, (by.get(section) ?? 0) + n)
    all += n
  }
  for (const [section, n] of by) by.set(section, n / all)
  return by
}

/** "40 s", "3 min", "1 h 5 min". */
export function spentLabel(seconds: number): string {
  const s = Math.round(seconds)
  if (s < 60) return `${s} s`
  const m = Math.round(s / 60)
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`
}

/** How often the review cites each section, by its heading's span id. */
export function citesBySection(sections: Sections, relied: ReadonlyMap<string, number> | null | undefined): Map<string, number> {
  const by = new Map<string, number>()
  for (const [spanId, n] of relied ?? []) {
    const section = sections.of.get(spanId)
    if (section) by.set(section, (by.get(section) ?? 0) + n)
  }
  return by
}
