// Pure parts of the reading room: stepping through sections, figures and marked passages, the
// reader's notes as gutter marks, and where the reader left off.
import type { HeadingEntry, ObjectEntry, Span } from '../source/adapters'
import type { SpanMark } from '../source/layers'
import type { RoomGroup, RoomTab } from './RoomTabs.vue'
import type { Note } from './types'

/** The heading `direction` steps from the one the reader is in; none past either end. */
export function stepHeading(outline: readonly HeadingEntry[], current: string | null, direction: 1 | -1): HeadingEntry | null {
  const at = current ? outline.findIndex((h) => h.span_id === current) : -1
  if (at === -1) return direction === 1 ? (outline[0] ?? null) : null
  return outline[at + direction] ?? null
}

/**
 * The object `direction` steps to from page `page`. `last` is the index of the
 * object the reader went to before, which breaks ties among objects on one page.
 */
export function stepObject(objects: readonly ObjectEntry[], page: number, last: number, direction: 1 | -1): number | null {
  const pageOf = (i: number) => objects[i]?.page ?? 0
  const here = last >= 0 && pageOf(last) === page
  if (direction === 1) {
    for (let i = 0; i < objects.length; i += 1) if (pageOf(i) > page || (pageOf(i) === page && (!here || i > last))) return i
    return null
  }
  for (let i = objects.length - 1; i >= 0; i -= 1) if (pageOf(i) < page || (here && pageOf(i) === page && i < last)) return i
  return null
}

/**
 * The marked passage `direction` steps to, in reading order. `from` is a place
 * in that order: the passage in hand, or half a step before the page in view so
 * the first mark on it comes next. Several marks on one span are one stop.
 */
export function stepMarked(marks: readonly SpanMark[], order: ReadonlyMap<string, number>, from: number, direction: 1 | -1): SpanMark | null {
  const stops = new Map<number, SpanMark>()
  for (const m of marks) {
    const at = order.get(m.spanId)
    if (at !== undefined && (!stops.has(at) || (m.quote && !stops.get(at)!.quote))) stops.set(at, m)
  }
  const sorted = [...stops].sort((a, b) => a[0] - b[0])
  const hit = direction === 1 ? sorted.find(([at]) => at > from) : sorted.filter(([at]) => at < from).pop()
  return hit?.[1] ?? null
}

/** Where j and k start: the passage in hand, else just before the first span on the page in view. */
export function readingPlace(order: ReadonlyMap<string, number>, spans: readonly Span[], held: string | undefined, page: number | null, direction: 1 | -1): number {
  if (held !== undefined && order.has(held)) return order.get(held)!
  const first = page === null ? -1 : spans.findIndex((s) => (s.locator.page ?? 0) >= page)
  return first >= 0 ? first - 0.5 : direction === 1 ? -0.5 : spans.length
}

/** Where the reader's dragged words sit on screen, for a menu beside them; null without any. */
export function selectionRect(): DOMRect | null {
  const range = window.getSelection()?.rangeCount ? window.getSelection()!.getRangeAt(0) : null
  const rect = range?.getBoundingClientRect()
  return rect && rect.width + rect.height > 0 ? rect : null
}

const TASK_LINE = /^(\s*[-*•]\s+\[)([ xX])(\]\s)/

/** Ticks or unticks the nth "- [ ]" box of a note, counted in the note's own order. */
export function tickTask(body: string, n: number): string {
  let at = -1
  return body
    .split('\n')
    .map((line) => {
      const m = TASK_LINE.exec(line)
      if (!m || ++at !== n) return line
      return m[1] + (m[2] === ' ' ? 'x' : ' ') + line.slice(m[1]!.length + 1)
    })
    .join('\n')
}

export const NOTES_LAYER = 'notes'

export function noteMarks(notes: readonly Note[]): SpanMark[] {
  return notes.flatMap((note) => {
    const spanId = note.anchor.span_ids[0]
    if (!spanId) return []
    const words = note.body.length > 80 ? `${note.body.slice(0, 79)}…` : note.body
    return [{ id: `note:${note.note_id}`, spanId, layer: NOTES_LAYER, shape: 'memo' as const, color: 'var(--pn-own-you)', label: `Your note: ${words}` }]
  })
}

/** Notes in the order they appear in the document; whole-document notes first. */
export function inReadingOrder(notes: readonly Note[], order: ReadonlyMap<string, number>): Note[] {
  const rank = (n: Note) => (n.anchor.span_ids[0] ? (order.get(n.anchor.span_ids[0]) ?? Infinity) : -1)
  return [...notes].sort((a, b) => rank(a) - rank(b) || a.created_at.localeCompare(b.created_at))
}

export interface ReadingPlace {
  page: number
  offset: number
}

const PLACES = 'protoneo.reading.places'
const KEEP = 100

function readPlaces(): Record<string, ReadingPlace> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(PLACES) ?? '{}')
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, ReadingPlace>) : {}
  } catch {
    return {}
  }
}

export function loadPlace(sourceId: string): ReadingPlace | null {
  const place = readPlaces()[sourceId]
  return place && Number.isFinite(place.page) && Number.isFinite(place.offset) ? place : null
}

/** Remembers the place; the most recent sources are kept, the oldest dropped. */
export function savePlace(sourceId: string, place: ReadingPlace): void {
  const places = readPlaces()
  delete places[sourceId]
  places[sourceId] = { page: place.page, offset: Math.round(place.offset) }
  const ids = Object.keys(places)
  for (const id of ids.slice(0, Math.max(0, ids.length - KEEP))) delete places[id]
  try {
    localStorage.setItem(PLACES, JSON.stringify(places))
  } catch {
    // The place just lasts for this page view.
  }
}

const NOTES_KEY = 'protoneo.reading.notes-layer'

/** Whether the reader's notes show on the page; on until turned off. */
export const notesLayerOn = (): boolean => localStorage.getItem(NOTES_KEY) !== 'off'

export function saveNotesLayer(on: boolean): void {
  try {
    localStorage.setItem(NOTES_KEY, on ? 'on' : 'off')
  } catch {
    // The choice just lasts for this page view.
  }
}

export interface GroupCounts {
  /** The source's noun, "paper" or "source". */
  noun: string
  asked: number
  notes: number
  aiText: boolean
  app: readonly RoomTab[]
  appLabel: string
  /** The app's own views of the source, read before the room's: a brief, a map of its claims. */
  lead?: readonly RoomTab[]
}

/** Where a span sits, as a note's card names it: "p. 6", or "s:042" for a source without pages. */
export function spanPlace(span: Pick<Span, 'seq' | 'locator'> | undefined): string | null {
  if (!span) return null
  return span.locator.page === null ? `s:${String(span.seq).padStart(3, '0')}` : `p. ${span.locator.page}`
}

/**
 * The room's views in three kinds of work, in their materials: the source's own
 * tools, the app's machines, your notes. Counts say what waits in a view; an
 * empty one shows none.
 */
export function roomGroups(c: GroupCounts): RoomGroup[] {
  const source: RoomTab[] = [
    ...(c.lead ?? []),
    { id: 'passage', label: 'Passage' },
    { id: 'ask', label: `Ask the ${c.noun}`, short: 'Ask', count: c.asked || null, keyHint: 'A' },
    ...(c.aiText ? [{ id: 'ai-text', label: 'AI-text style signal', short: 'AI text' }] : []),
  ]
  return [
    { id: 'source', label: c.noun.replace(/^./, (ch) => ch.toUpperCase()), sign: 'paper', tabs: source },
    ...(c.app.length ? [{ id: 'app', label: c.appLabel, sign: 'pencil' as const, tabs: c.app }] : []),
    { id: 'yours', label: 'Notes', sign: 'ink', tabs: [{ id: 'notes', label: 'Notes', count: c.notes || null, keyHint: 'N' }] },
  ]
}
