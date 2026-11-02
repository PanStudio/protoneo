import { describe, expect, it } from 'vitest'
import type { SpanBox } from './highlight'
import { normalizeQuote, passageFrom, spanAtPoint, type PageFrame } from './selection'

const box = (spanId: string, seq: number, left: number, top: number, width: number, height: number): SpanBox => ({ spanId, seq, left, top, width, height })

// Page 1 at scale 2 with its corner at client (100, 50): two columns of two spans.
const frames: PageFrame[] = [{ page: 1, left: 100, top: 50, right: 100 + 1200, bottom: 50 + 1600, scale: 2 }]
const spans = new Map([[1, [box('b', 2, 50, 200, 240, 100), box('a', 1, 50, 100, 240, 90), box('c', 3, 320, 100, 240, 90)]]])
const client = (x0: number, y0: number, x1: number, y1: number) => ({ left: 100 + x0 * 2, top: 50 + y0 * 2, right: 100 + x1 * 2, bottom: 50 + y1 * 2 })

describe('passageFrom', () => {
  it('finds the spans under a selection in reading order, whatever order the rects arrive in', () => {
    const { selection, highlight } = passageFrom('first line\nsecond', [client(60, 205, 200, 217), client(60, 170, 280, 182)], frames, spans)
    expect(selection).toEqual({ spanIds: ['a', 'b'], quote: 'first line second', page: 1 })
    expect(highlight.get(1)?.[0]).toMatchObject({ left: 60, top: 170, width: 220, height: 12 })
  })

  it('leaves out a neighbouring span that a tall text run only grazes, and the other column', () => {
    const { selection } = passageFrom('x', [client(60, 178, 200, 202)], frames, spans)
    expect(selection.spanIds).toEqual(['a'])
  })

  it('drops rects outside every page and empty line-break rects', () => {
    const { selection, highlight } = passageFrom('x', [{ left: 0, top: 0, right: 50, bottom: 40 }, client(60, 110, 60, 122)], frames, spans)
    expect(selection).toEqual({ spanIds: [], quote: 'x', page: null })
    expect(highlight.size).toBe(0)
  })

  it('joins runs on one line into one box so a tint has no seams', () => {
    const { highlight } = passageFrom('x', [client(60, 110, 120, 122), client(119, 110, 200, 122)], frames, spans)
    expect(highlight.get(1)).toEqual([{ left: 60, top: 110, width: 140, height: 12 }])
  })
})

describe('normalizeQuote', () => {
  it('turns line breaks into spaces and rejoins a word split across lines', () => {
    expect(normalizeQuote('  the sched-\nuler runs\r\n  twice\n')).toBe('the scheduler runs twice')
    expect(normalizeQuote('Linux-\nBased')).toBe('Linux- Based')
    expect(normalizeQuote('at-least-\nonce')).toBe('at-least-once')
  })
})

describe('spanAtPoint', () => {
  it('picks the tightest span when boxes nest and nothing outside them', () => {
    const list = [box('outer', 1, 0, 0, 100, 100), box('inner', 2, 10, 10, 20, 20)]
    expect(spanAtPoint(list, 15, 15)?.spanId).toBe('inner')
    expect(spanAtPoint(list, 50, 50)?.spanId).toBe('outer')
    expect(spanAtPoint(list, 150, 50)).toBeNull()
  })
})
