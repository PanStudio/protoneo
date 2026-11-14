// Time on a paper, kept in this browser beside the pages read: in total and by
// section. A second counts while the paper is on screen in a visible tab and the
// reader has touched the room in the last few minutes; it is shared among the
// sections in view.
import { computed, onScopeDispose, provide, shallowRef } from 'vue'
import type { HeadingEntry, Span } from '../source/adapters'
import { headingReadKey, type HeadingRead } from '../source/navigator'
import { useSourceStore } from '../stores/source'
import { sectionsOf, shareOf, stateOf, type Sections } from './sections'

const KEY = 'protoneo.reading.time'
const KEEP = 100
/** No input for this long and the reader has stepped away. */
export const IDLE_MS = 180_000
const SAVE_EVERY = 15

export interface Spent {
  total: number
  /** Seconds by section, keyed by the heading's span id. */
  sections: Record<string, number>
}

function readAll(): Record<string, Spent> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, Spent>) : {}
  } catch {
    return {}
  }
}

const live = shallowRef<Record<string, Spent> | null>(null)
const all = () => (live.value ??= readAll())

export function spentOn(sourceId: string): Spent {
  const entry = all()[sourceId]
  return entry && typeof entry.total === 'number' && entry.sections && typeof entry.sections === 'object' ? entry : { total: 0, sections: {} }
}

/** Adds a second, shared as `share` gives it; the most recent sources are kept. */
export function addSecond(sourceId: string, share: ReadonlyMap<string, number>): void {
  const was = spentOn(sourceId)
  const sections = { ...was.sections }
  for (const [id, part] of share) sections[id] = Math.round(((sections[id] ?? 0) + part) * 100) / 100
  const next = { ...all() }
  delete next[sourceId]
  next[sourceId] = { total: was.total + 1, sections }
  const ids = Object.keys(next)
  for (const id of ids.slice(0, Math.max(0, ids.length - KEEP))) delete next[id]
  live.value = next
}

function save(): void {
  try {
    if (live.value) localStorage.setItem(KEY, JSON.stringify(live.value))
  } catch {
    // The time just lasts for this page view.
  }
}

const built = new WeakMap<readonly Span[], { outline: readonly HeadingEntry[]; sections: Sections }>()

/** The source's sections once its spans are in, built once for each spans and outline. */
export function sectionsFor(sourceId: string): Sections | null {
  const store = useSourceStore(sourceId)
  const { spans } = store
  const { outline } = store.structure
  if (!spans.length) return null
  const hit = built.get(spans)
  if (hit?.outline === outline) return hit.sections
  const sections = sectionsOf(outline, spans)
  built.set(spans, { outline, sections })
  return sections
}

/**
 * Lends the source's contents each section's reading. The count moves every second;
 * the lookup changes only when a section's state does, so the contents redraw rarely.
 */
export function provideHeadingReads(sourceId: () => string): void {
  const states = computed<Map<string, HeadingRead>>((was) => {
    const sections = sectionsFor(sourceId())
    const spent = spentOn(sourceId())
    const next = new Map<string, HeadingRead>(sections?.list.map((s) => [s.spanId, s.words ? stateOf(spent.sections[s.spanId] ?? 0, s.words) : null]) ?? [])
    return was && was.size === next.size && [...next].every(([id, state]) => was.get(id) === state) ? was : next
  })
  provide(headingReadKey, (spanId) => states.value.get(spanId) ?? null)
}

const ACTIVITY = ['pointermove', 'pointerdown', 'keydown', 'wheel', 'touchstart'] as const

/** Counts the reader's time while `seen` names spans on screen and `shown` says the paper is visible. */
export function useReadingClock(opts: {
  sourceId: () => string
  sections: () => Sections | null
  seen: () => readonly string[] | null | undefined
  shown: () => boolean
}): void {
  let last = Date.now()
  let ticks = 0
  const touch = () => (last = Date.now())
  const tick = () => {
    if (document.hidden || Date.now() - last > IDLE_MS || !opts.shown()) return
    const sections = opts.sections()
    const seen = opts.seen()
    if (!sections || !seen?.length) return
    const share = shareOf(seen, sections)
    if (!share.size) return
    addSecond(opts.sourceId(), share)
    if (++ticks % SAVE_EVERY === 0) save()
  }
  const timer = window.setInterval(tick, 1000)
  const onHide = () => document.hidden && save()
  for (const e of ACTIVITY) window.addEventListener(e, touch, { passive: true, capture: true })
  window.addEventListener('scroll', touch, { passive: true, capture: true })
  document.addEventListener('visibilitychange', onHide)
  window.addEventListener('pagehide', save)
  onScopeDispose(() => {
    clearInterval(timer)
    for (const e of ACTIVITY) window.removeEventListener(e, touch, { capture: true })
    window.removeEventListener('scroll', touch, { capture: true })
    document.removeEventListener('visibilitychange', onHide)
    window.removeEventListener('pagehide', save)
    save()
  })
}
