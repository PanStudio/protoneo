import { afterEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'
import type { HeadingEntry, Span } from '../source/adapters'
import { spansInView } from '../source/navigator'
import { addSecond, IDLE_MS, spentOn, useReadingClock } from './clock'
import { sectionsOf, shareOf, spentLabel, stateOf } from './sections'

const span = (seq: number, text: string, page = 1): Span => ({
  spanId: `s:${seq}`,
  seq,
  kind: 'text',
  text,
  locator: { page, bbox: null, charStart: null, charEnd: null, file: null, lineStart: null, lineEnd: null, sectionPath: [] },
})
const head = (seq: number, title: string, depth = 1): HeadingEntry => ({ span_id: `s:${seq}`, title, depth })
const words = (n: number) => Array.from({ length: n }, () => 'w').join(' ')

const spans = [span(1, 'Abstract'), span(2, words(40)), span(3, 'Method'), span(4, words(100), 2), span(5, words(20), 2)]
const sections = sectionsOf([head(1, 'Abstract'), head(3, 'Method')], spans)

describe('sections', () => {
  it('files each span under the last heading before it and counts its words', () => {
    expect(sections.list.map((s) => [s.title, s.words, s.page])).toEqual([['Abstract', 41, 1], ['Method', 121, 1]])
    expect(sections.of.get('s:5')).toBe('s:3')
  })

  it('reads a section once two-fifths of its reading time is spent, and skims it before that', () => {
    expect(stateOf(1, 100)).toBe('unread')
    expect(stateOf(5, 100)).toBe('skimmed')
    expect(stateOf(10, 100)).toBe('read')
    expect(stateOf(2, 3)).toBe('read')
  })

  it('shares a second among the sections in view by their words on screen', () => {
    const share = shareOf(['s:2', 's:3', 's:4', 'nowhere'], sections)
    expect(share.get('s:1')).toBeCloseTo(40 / 141)
    expect(share.get('s:3')).toBeCloseTo(101 / 141)
  })

  it('names time briefly', () => {
    expect([spentLabel(42), spentLabel(185), spentLabel(3900), spentLabel(7200)]).toEqual(['42 s', '3 min', '1 h 5 min', '2 h'])
  })
})

describe('spans in view', () => {
  const box = (spanId: string, top: number) => ({ spanId, seq: 0, left: 0, top, width: 10, height: 10 })
  const boxes = new Map([
    [1, [box('a', 0), box('b', 700)]],
    [2, [box('c', 5), box('d', 500)]],
  ])

  it('keeps the boxes that reach between the top and bottom edges, across pages', () => {
    expect(spansInView(boxes, { page: 1, y: 650 }, { page: 2, y: 100 })).toEqual(['b', 'c'])
    expect(spansInView(boxes, { page: 1, y: 5 }, { page: 1, y: 200 })).toEqual(['a'])
  })
})

describe('the reading clock', () => {
  afterEach(() => {
    vi.useRealTimers()
    localStorage.clear()
  })

  it('adds seconds by section and keeps them', () => {
    addSecond('src', new Map([['s:1', 0.25], ['s:3', 0.75]]))
    addSecond('src', new Map([['s:3', 1]]))
    expect(spentOn('src')).toEqual({ total: 2, sections: { 's:1': 0.25, 's:3': 1.75 } })
  })

  it('counts while the paper is shown and the reader is about, and stops when they step away', () => {
    vi.useFakeTimers()
    let shown = true
    const scope = effectScope()
    scope.run(() => useReadingClock({ sourceId: () => 'clock', sections: () => sections, seen: () => ['s:4'], shown: () => shown }))
    vi.advanceTimersByTime(3000)
    shown = false
    vi.advanceTimersByTime(2000)
    expect(spentOn('clock').total).toBe(3)
    shown = true
    vi.advanceTimersByTime(IDLE_MS)
    const away = spentOn('clock').total
    vi.advanceTimersByTime(10_000)
    expect(spentOn('clock').total).toBe(away)
    window.dispatchEvent(new Event('keydown'))
    vi.advanceTimersByTime(2000)
    expect(spentOn('clock').total).toBe(away + 2)
    scope.stop()
    expect(JSON.parse(localStorage.getItem('protoneo.reading.time')!).clock).toEqual({ total: away + 2, sections: { 's:3': away + 2 } })
  })
})
