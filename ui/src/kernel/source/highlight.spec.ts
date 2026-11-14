import { describe, expect, it } from 'vitest'
import { toSpan, viewMode, toSourceInfo, type Anchor } from './adapters'
import { anchorIndex, layerMarks, lineSpans, marks, pageRects, textSegments } from './highlight'
import type { SpanMark } from './layers'

const spans = [
  toSpan({ span_id: 's1', seq: 1, kind: 'heading', locator: { page: 1, bbox: [63, 83.75, 549, 118.4], char_start: 0, char_end: 5 } }),
  toSpan({ span_id: 's2', seq: 2, kind: 'paragraph', locator: { page: 1, bbox: [53.8, 188.8, 295.5, 431.3], char_start: 7, char_end: 20 } }),
  toSpan({ span_id: 's3', seq: 3, kind: 'paragraph', locator: { page: 2, bbox: [300, 40, 550, 90], char_start: 15, char_end: 30 } }),
  toSpan({ span_id: 's4', seq: 4, kind: 'paragraph', locator: { char_start: 40, char_end: 99 } }),
]
const anchor = (id: string, span_id: string, status: string): Anchor => ({ id, span_id, quote: 'q', label: id, status })
const anchors = [anchor('a1', 's2', 'verified'), anchor('a2', 's2', 'unverified'), anchor('a3', 's3', 'verified'), anchor('a4', 'nope', 'verified')]

describe('marks', () => {
  it('marks anchored and focused spans with the worst citation status', () => {
    const m = marks(spans, anchors, 's1')
    expect([...m.keys()]).toEqual(['s1', 's2', 's3'])
    expect(m.get('s1')).toEqual({ spanId: 's1', anchorIds: [], status: null, focused: true })
    expect(m.get('s2')).toMatchObject({ anchorIds: ['a1', 'a2'], status: 'unverified', focused: false })
    expect(anchorIndex(spans, anchors).unresolved.map((a) => a.id)).toEqual(['a4'])
  })
})

describe('layerMarks', () => {
  const mark = (id: string, spanId: string, extra: Partial<SpanMark> = {}): SpanMark => ({ id, spanId, layer: 'panel', shape: 'tick', color: 'var(--pn-ink)', label: id, ...extra })

  it('carries the strongest tint and draws a span hollow only when every mark on it is', () => {
    const m = layerMarks([mark('n', 's1', { hollow: true }), mark('a', 's2', { tint: 'signal' }), mark('b', 's2', { hollow: true, tint: 'warn' }), mark('c', 's2', { tint: 'accent' }), mark('d', 's3', { tint: 'warn' })], 's9')
    expect(m.get('s1')).toMatchObject({ status: null, hollow: true, focused: false })
    expect(m.get('s1')!.tint).toBeUndefined()
    expect(m.get('s2')).toMatchObject({ anchorIds: ['a', 'b', 'c'], tint: 'warn', hollow: false })
    expect(m.get('s3')).toMatchObject({ tint: 'warn', hollow: false })
    expect(m.get('s9')).toEqual({ spanId: 's9', anchorIds: [], status: null, focused: true })
  })
})

describe('pageRects', () => {
  const m = marks(spans, anchors, 's1')
  const heights = new Map([
    [1, 792],
    [2, 792],
  ])

  it('maps top-left bboxes in PDF points directly to page coordinates', () => {
    const rects = pageRects(spans, m, heights)
    expect(rects.get(1)!.map((r) => [r.spanId, r.left, r.top, +r.width.toFixed(2), +r.height.toFixed(2)])).toEqual([
      ['s1', 63, 83.75, 486, 34.65],
      ['s2', 53.8, 188.8, 241.7, 242.5],
    ])
    expect(rects.get(2)!.map((r) => r.spanId)).toEqual(['s3'])
  })

  it('flips bottom-left bboxes against the page height', () => {
    const rects = pageRects(spans, m, heights, 'bottom_left')
    expect(rects.get(2)![0]).toMatchObject({ left: 300, top: 792 - 90, height: 50 })
  })
})

describe('textSegments', () => {
  const text = 'Title\n\nFirst paragraph text and more.'

  it('covers the text exactly once with clickable span segments', () => {
    const segs = textSegments(text, spans, marks(spans, anchors, null))
    expect(segs.map((s) => s.text).join('')).toBe(text)
    expect(segs.map((s) => [s.spanId, s.start, s.mark?.status ?? null])).toEqual([
      ['s1', 0, null],
      [null, 5, null],
      ['s2', 7, 'unverified'],
      // s3 overlaps s2; it is clipped to start where s2 ends.
      ['s3', 20, 'verified'],
      [null, 30, null],
    ])
  })

  it('drops ranges past the end of the text', () => {
    const segs = textSegments('short', spans, new Map())
    expect(segs.map((s) => s.spanId)).toEqual(['s1'])
  })
})

describe('lineSpans and viewMode', () => {
  const tex = [
    toSpan({ span_id: 't1', locator: { file: 'main.tex', line_start: 3, line_end: 5 } }),
    toSpan({ span_id: 't2', locator: { file: 'main.tex', line_start: 5 } }),
    toSpan({ span_id: 't3', locator: { file: 'intro.tex', line_start: 1, line_end: 2 } }),
  ]

  it('maps each line of a file to the spans covering it', () => {
    expect([...lineSpans('main.tex', tex)]).toEqual([
      [3, ['t1']],
      [4, ['t1']],
      [5, ['t1', 't2']],
    ])
  })

  it('picks the renderer from the span locators', () => {
    const pdf = toSourceInfo({ source_id: 'x', mime: 'application/pdf', status: 'ready' })
    expect(viewMode(pdf, spans)).toBe('pdf')
    expect(viewMode(pdf, [spans[3]!])).toBe('markdown')
    expect(viewMode(toSourceInfo({ source_id: 'y' }), tex)).toBe('latex')
  })
})
