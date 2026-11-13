// Pure parts of the reading room: stepping through sections and figures, the
// reader's notes as gutter marks, and where the reader left off.
import type { HeadingEntry, ObjectEntry } from '../source/adapters'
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
}

/**
 * The room's views in three kinds of work, in their materials: the source's own
 * tools, the app's machines, your notes. Counts say what waits in a view; an
 * empty one shows none.
 */
export function roomGroups(c: GroupCounts): RoomGroup[] {
  const source: RoomTab[] = [
    { id: 'passage', label: 'Passage' },
    { id: 'ask', label: `Ask the ${c.noun}`, short: 'Ask', count: c.asked || null, keyHint: 'A' },
    ...(c.aiText ? [{ id: 'ai-text', label: 'AI text estimate', short: 'AI text' }] : []),
  ]
  return [
    { id: 'source', label: c.noun.replace(/^./, (ch) => ch.toUpperCase()), sign: 'paper', tabs: source },
    ...(c.app.length ? [{ id: 'app', label: c.appLabel, sign: 'pencil' as const, tabs: c.app }] : []),
    { id: 'yours', label: 'Notes', sign: 'ink', tabs: [{ id: 'notes', label: 'Notes', count: c.notes || null, keyHint: 'N' }] },
  ]
}
