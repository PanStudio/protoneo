// Pure helpers for the navigator and inspector: which heading the reader is in,
// plain words for structure statuses and flags, and table text as rows.
import type { InjectionKey, Ref } from 'vue'
import type { HeadingEntry, ObjectEntry, ReferenceEntry, Span } from './adapters'
import type { SpanBox } from './highlight'
import { printed } from './printed'

/** The navigator's open groups, shared with groups an embedder adds to it. */
export const navGroupsKey: InjectionKey<{ open: Ref<Set<string>>; toggle: (id: string) => void }> = Symbol('nav-groups')

/** How far the reader has read a heading's section; null where it has no words of its own to read. */
export type HeadingRead = 'read' | 'skimmed' | 'unread' | null
/** Lent by a wrapper that keeps the reader's count, so the contents can show it. */
export const headingReadKey: InjectionKey<(spanId: string) => HeadingRead> = Symbol('heading-read')

/** A top section with its subsections: read once every part with words is, skimmed once any part was opened. */
export function sectionRead(parts: readonly HeadingRead[]): HeadingRead {
  const known = parts.filter((p) => p !== null)
  if (!known.length) return null
  if (known.every((p) => p === 'read')) return 'read'
  return known.some((p) => p !== 'unread') ? 'skimmed' : 'unread'
}

export const OBJECT_STATUS: Record<ObjectEntry['status'], { word: string; tone: 'ok' | 'warn' | 'neutral' }> = {
  described: { word: 'Described', tone: 'ok' },
  not_described: { word: 'Not described', tone: 'warn' },
  decoded: { word: 'Decoded', tone: 'ok' },
  not_decoded: { word: 'Not decoded', tone: 'warn' },
  parsed: { word: 'Parsed', tone: 'neutral' },
}

export const REFERENCE_FLAG: Record<ReferenceEntry['flags'][number], string> = {
  no_identifier: 'No DOI or link',
  no_year: 'No year',
  never_cited: 'Never cited in the text',
  unparsed: 'Could not be parsed',
}

export interface HeadingPlace {
  spanId: string
  page: number
  top: number
}

/** Where each heading of the outline sits, in outline order, for repeated lookups while scrolling. */
export function headingTrack(outline: readonly HeadingEntry[], boxes: ReadonlyMap<number, readonly SpanBox[]>): HeadingPlace[] {
  const place = new Map<string, { page: number; top: number }>()
  for (const [p, list] of boxes) for (const box of list) place.set(box.spanId, { page: p, top: box.top })
  return outline.flatMap((h) => {
    const at = place.get(h.span_id)
    return at ? [{ spanId: h.span_id, ...at }] : []
  })
}

/** The last heading of `track` at or above page `page`, `y` points down. Above them all, `first`. */
export function headingAt(track: readonly HeadingPlace[], first: string | null, page: number, y: number): string | null {
  let best = first
  for (const at of track) if (at.page < page || (at.page === page && at.top <= y + 1)) best = at.spanId
  return best
}

/** The spans with a box between two points of the document, each a page and y in points, in page order. */
export function spansInView(
  boxes: ReadonlyMap<number, readonly SpanBox[]>,
  from: { page: number; y: number },
  to: { page: number; y: number },
): string[] {
  const seen = new Set<string>()
  for (let p = from.page; p <= to.page; p++) {
    for (const box of boxes.get(p) ?? []) {
      if ((p > from.page || box.top + box.height > from.y) && (p < to.page || box.top < to.y)) seen.add(box.spanId)
    }
  }
  return [...seen]
}

/** The last heading at or above a point in the document, as page and y in points. Above them all, the first. */
export function currentHeading(
  outline: readonly HeadingEntry[],
  boxes: ReadonlyMap<number, readonly SpanBox[]>,
  page: number,
  y: number,
): string | null {
  return headingAt(headingTrack(outline, boxes), outline[0]?.span_id ?? null, page, y)
}

/** A short name for a span: its number, then where it sits (by the outline's path, when given). */
export function spanLabel(span: Span, path: readonly string[] | null = null): string {
  const parts = [`s:${String(span.seq).padStart(3, '0')}`]
  if (span.locator.page !== null) parts.push(`p. ${span.locator.page}`)
  const section = (path ?? span.locator.sectionPath).at(-1)
  if (section) parts.push(section)
  return parts.join(' · ')
}

const plainTitle = (text: string) => text.replace(/\s+/g, ' ').trim().toLowerCase()

/**
 * The headings each span sits under, by the outline. A parse's own section path names
 * whatever it took for a heading (a figure's label, a sentence's end); the outline has
 * those out. The document's title, when given, is no section. Titles set in capitals
 * come out of them, as the outline shows them.
 */
export function sectionPaths(outline: readonly HeadingEntry[], spans: readonly Span[], title: string | null = null): Map<string, string[]> {
  const heads = new Map(outline.map((h) => [h.span_id, h]))
  const skip = title ? plainTitle(title) : null
  const open: HeadingEntry[] = []
  const out = new Map<string, string[]>()
  for (const span of [...spans].sort((a, b) => a.seq - b.seq)) {
    const head = heads.get(span.spanId)
    if (head) {
      while (open.length && open[open.length - 1]!.depth >= head.depth) open.pop()
      open.push(head)
    }
    out.set(span.spanId, open.filter((h) => plainTitle(h.title) !== skip).map((h) => printed(h.title).text))
  }
  return out
}

/** A pipe table's cells, or null when the text is not a pipe table. */
export function pipeTable(text: string): string[][] | null {
  // The parse may fold the caption, or a note under the table, into its text: only the
  // one run of pipe lines is the table.
  const all = text.split('\n').map((l) => l.trim()).filter(Boolean)
  const from = all.findIndex((l) => l.startsWith('|'))
  const to = from < 0 ? -1 : all.findIndex((l, i) => i > from && !l.startsWith('|'))
  const lines = from < 0 ? [] : all.slice(from, to < 0 ? undefined : to)
  if (lines.length < 2 || all.slice(from + lines.length).some((l) => l.startsWith('|'))) return null
  return lines
    .filter((l) => !/^\|[\s:|-]+\|?$/.test(l))
    .map((l) => l.replace(/^\||\|$/g, '').split('|').map((c) => c.trim()))
}

const MACHINE_PREFIX = /^\[(Figure description|Equation description)\]\s*/
const PLACEHOLDER = /^\[[^\]]* not (decoded|described)\]$/i

/** A figure or equation span the reading model described: its words are the model's, not the source's. */
export function describedAs(span: Span | null): 'figure' | 'equation' | null {
  const kind = span ? MACHINE_PREFIX.exec(span.text)?.[1] : undefined
  return kind ? (kind.startsWith('Figure') ? 'figure' : 'equation') : null
}

/** A span's generated description without its storage prefix; a stored placeholder is no description. */
export function descriptionText(span: Span | null): string {
  const text = span ? span.text.replace(MACHINE_PREFIX, '').trim() : ''
  return PLACEHOLDER.test(text) ? '' : text
}
