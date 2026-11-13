import { describe, expect, it } from 'vitest'
import { findKey, placeQuote, quoteIn, quoteKey, type TextRun, type ToView } from './quote'

// A page 800 points tall with a plain flip, as pdf.js gives for an unrotated page.
const toView: ToView = (x, y) => [x, 800 - y]
// Each character 5 points wide, 10 points tall, one run per line.
const line = (str: string, row: number, x = 50): TextRun => ({ str, x, y: 700 - row * 12, width: str.length * 5, height: 10 })

describe('quoteKey', () => {
  it('keeps letters and digits only, folded', () => {
    expect(quoteKey('The “ﬁrst” step — 2.9×!')).toBe('thefirststep29')
  })

  it('reads mathematical letters as their plain forms', () => {
    expect(quoteKey('𝑥 + 𝑦')).toBe('xy')
  })
})

describe('findKey', () => {
  it('finds a quote whole', () => {
    expect(findKey('abcdefghij', 'cdef')).toEqual([2, 6])
  })

  it('places nothing too short to be sure of', () => {
    expect(findKey('abcdefghij', 'abc')).toBeNull()
  })

  it('places a long quote by its two ends when its middle differs', () => {
    const quote = `${'a'.repeat(20)}MIDDLE${'b'.repeat(30)}`.toLowerCase()
    const key = `xx${'a'.repeat(20)}other${'b'.repeat(30)}yy`
    expect(findKey(key, quote)).toEqual([2, 57])
  })

  it('does not stretch two ends found far apart into one quote', () => {
    const quote = `${'a'.repeat(20)}${'c'.repeat(10)}${'b'.repeat(20)}`
    const key = `${'a'.repeat(20)}${'z'.repeat(200)}${'b'.repeat(20)}`
    expect(findKey(key, quote)).toBeNull()
  })
})

describe('placeQuote', () => {
  it('boxes the quoted words on each line they run across', () => {
    const runs = [line('Our results show that load-', 0), line('store access moves a line.', 1)]
    const boxes = placeQuote(runs, 'that loadstore access', toView)!
    expect(boxes).toHaveLength(2)
    // "that " starts at character 17 of the first line.
    expect(boxes[0]!.left).toBeCloseTo(50 + 17 * 5)
    expect(boxes[0]!.top).toBeCloseTo(800 - (700 + 8.5))
    expect(boxes[1]!.left).toBeCloseTo(50)
    expect(boxes[1]!.width).toBeCloseTo(12 * 5)
  })

  it('finds a quote despite spacing, hyphens and typographic marks', () => {
    const runs = [line('a “widening” gap — from 2.9× at one', 0)]
    expect(placeQuote(runs, 'widening" gap - from 2.9 ×', toView)).not.toBeNull()
  })

  it('says so when the words are not on the page', () => {
    expect(placeQuote([line('Nothing to see here at all.', 0)], 'a claim the paper never made', toView)).toBeNull()
  })

  it('prefers the words inside the cited span over the same words elsewhere', () => {
    const runs = [line('the latency drops by half', 0), line('the latency drops by half', 30)]
    const within = { left: 40, top: 800 - (700 - 30 * 12) - 15, width: 200, height: 20 }
    const boxes = placeQuote(runs, 'latency drops', toView, within)!
    expect(boxes[0]!.top).toBeGreaterThan(within.top - 1)
  })

  it('falls back to the whole page when the span box holds no match', () => {
    const runs = [line('elsewhere on the page', 0)]
    const within = { left: 0, top: 600, width: 100, height: 20 }
    expect(placeQuote(runs, 'elsewhere on', toView, within)).not.toBeNull()
  })
})

describe('quoteIn', () => {
  it('matches a quote inside a passage as the reader would', () => {
    expect(quoteIn('Memory Aperture load/store access moves a single cache line in about 600 ns.', 'load-store access moves')).toBe(true)
    expect(quoteIn('Memory Aperture load/store access', 'about 900 ns')).toBe(false)
  })
})
