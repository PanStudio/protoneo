// How much of each document the reader has read, kept in this browser. A page
// counts once it has stayed at the top of the view for a few seconds; reaching
// the end of the document counts the pages still on screen. Pages are stored as
// ranges ("1-4,7"), for the most recent sources.
import { shallowRef } from 'vue'
import type { PdfPosition } from '../source/PdfPane.vue'

export const DWELL_MS = 3000
const KEY = 'protoneo.reading.progress'
const KEEP = 100

interface Stored {
  pages: number
  read: string
}

export interface SourceProgress {
  pages: number
  read: ReadonlySet<number>
  /** Share of pages read, 0 to 1. */
  share: number
}

export function toRanges(pages: Iterable<number>): string {
  const sorted = [...new Set(pages)].sort((a, b) => a - b)
  const out: string[] = []
  for (let i = 0; i < sorted.length; ) {
    let j = i
    while (j + 1 < sorted.length && sorted[j + 1] === sorted[j]! + 1) j++
    out.push(i === j ? `${sorted[i]}` : `${sorted[i]}-${sorted[j]}`)
    i = j + 1
  }
  return out.join(',')
}

export function fromRanges(text: string, max = Infinity): Set<number> {
  const out = new Set<number>()
  for (const part of text.split(',')) {
    const [a, b = a] = part.split('-').map(Number)
    if (!Number.isInteger(a) || !Number.isInteger(b) || a! < 1) continue
    for (let p = a!; p <= Math.min(b!, max); p++) out.add(p)
  }
  return out
}

/** Read pages as runs, for drawing: [first, last] pairs. */
export function runsOf(read: ReadonlySet<number>): [number, number][] {
  return toRanges(read)
    .split(',')
    .filter(Boolean)
    .map((r) => {
      const [a, b = a] = r.split('-').map(Number)
      return [a!, b!]
    })
}

function readAll(): Record<string, Stored> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, Stored>) : {}
  } catch {
    return {}
  }
}

const stored = shallowRef<Record<string, Stored> | null>(null)

function all(): Record<string, Stored> {
  if (stored.value === null) {
    stored.value = readAll()
    window.addEventListener('storage', (e) => {
      if (e.key === KEY) stored.value = readAll()
    })
  }
  return stored.value
}

export function progressOf(sourceId: string): SourceProgress | null {
  const entry = all()[sourceId]
  if (!entry || !Number.isInteger(entry.pages) || entry.pages < 1 || typeof entry.read !== 'string') return null
  const read = fromRanges(entry.read, entry.pages)
  return { pages: entry.pages, read, share: read.size / entry.pages }
}

/** Counts pages `from` to `to` as read; the most recent sources are kept, the oldest dropped. */
export function markRead(sourceId: string, pages: number, from: number, to = from): void {
  const was = progressOf(sourceId)
  const read = new Set(was && was.pages === pages ? was.read : [])
  const before = read.size
  for (let p = Math.max(1, from); p <= Math.min(pages, to); p++) read.add(p)
  if (was && was.pages === pages && read.size === before) return
  const next = { ...readAll() }
  delete next[sourceId]
  next[sourceId] = { pages, read: toRanges(read) }
  const ids = Object.keys(next)
  for (const id of ids.slice(0, Math.max(0, ids.length - KEEP))) delete next[id]
  stored.value = next
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    // Progress just lasts for this page view.
  }
}

/** Follows the reader's position and counts a page once they stay on it. */
export function pageDwell(sourceId: () => string, dwell = DWELL_MS): { at(position: PdfPosition): void; stop(): void } {
  let timer = 0
  let key = ''

  function at(position: PdfPosition): void {
    // At the end of the document every page from the top one down is on screen.
    const end = position.fraction >= 0.999 ? position.pages : position.page
    const next = `${sourceId()}:${position.page}:${end}`
    if (next === key) return
    clearTimeout(timer)
    key = next
    const id = sourceId()
    timer = window.setTimeout(() => markRead(id, position.pages, position.page, end), dwell)
  }

  function stop(): void {
    clearTimeout(timer)
    key = ''
  }

  return { at, stop }
}
