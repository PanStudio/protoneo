import { describe, expect, it } from 'vitest'
import { findKey, findPieces, placeAcross, placeQuote, quoteIn, quoteKey, quotePieces, splitAcross, type TextRun, type ToView } from './quote'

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

describe('findPieces', () => {
  it('splits a quote where an ellipsis leaves words out, bracketed or not', () => {
    expect(quotePieces('flows through MCP servers ... HPC tools […] are campaign-level')).toEqual(['flowsthroughmcpservers', 'hpctools', 'arecampaignlevel'])
  })

  it('finds each piece after the last, and nothing when one is missing or out of order', () => {
    const key = 'xxfirstpartyyyyyyyyysecondpartzz'
    expect(findPieces(key, ['firstpart', 'secondpart'])).toEqual([[2, 11], [20, 30]])
    expect(findPieces(key, ['secondpart', 'firstpart'])).toBeNull()
    expect(findPieces(key, ['firstpart', 'thirdpart'])).toBeNull()
  })

  it('does not join pieces a page apart into one quote', () => {
    expect(findPieces(`firstpart${'y'.repeat(3000)}secondpart`, ['firstpart', 'secondpart'])).toBeNull()
  })
})

describe('placeQuote', () => {
  it('paints the pieces of a quote that leaves words out, and not the words between', () => {
    const runs = [line('All agent action flows through MCP servers, which', 0), line('the scheduler never sees. HPC tools are campaign-level.', 1)]
    const boxes = placeQuote(runs, 'All agent action flows through MCP servers ... HPC tools are campaign-level', toView)!
    expect(boxes).toHaveLength(2)
    expect(boxes[0]!.width).toBeCloseTo('All agent action flows through MCP servers'.length * 5)
    // "HPC" starts after "the scheduler never sees. " on the second line.
    expect(boxes[1]!.left).toBeCloseTo(50 + 26 * 5)
  })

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

  it('paints a quoted table row whose merged cell the parse repeated, as the page prints it once', () => {
    const runs = [line('Transformer (big)', 0), line('28.4', 0, 160), line('41.8', 0, 200), line('2.3 · 10', 0, 260), line('19', 0, 300)]
    const boxes = placeQuote(runs, '| Transformer (big) | 28.4 | 41.8 | 2 . 3 · 10 19 | 2 . 3 · 10 19 |', toView)!
    expect(boxes).not.toBeNull()
    expect(boxes[0]!.left).toBeCloseTo(50)
    expect(placeQuote(runs, '| Transformer (big) | 28.4 | 99.9 | 2 . 3 · 10 19 | 2 . 3 · 10 19 |', toView)).toBeNull()
  })

  it('reads a paragraph on past the figure set into it', () => {
    const runs = [
      line('the campaign state checkpoints to the durable store after', 0),
      line('0 2 4 6 8 10 Campaign survival count (of 10)', 2, 300),
      line('Fig. 7. Campaign survival under injected facility events.', 20, 300),
      line('every step, and a monitor polls that job set.', 1),
    ]
    const boxes = placeQuote(runs, 'the campaign state checkpoints to the durable store after every step', toView)!
    expect(boxes.map((b) => b.left)).toEqual([50, 50])
    expect(boxes[1]!.width).toBeCloseTo('every step'.length * 5)
    expect(placeQuote(runs, 'the campaign state checkpoints to the durable store after every hour', toView)).toBeNull()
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

describe('placeAcross', () => {
  // The foot of one page, then the next page's running head and its first lines.
  const foot = [line('the procedure is repeated ten times. Failed jobs are', 50), line('usually small, i.e., they', 51)]
  const top = [line('IEEE TRANSACTIONS ON PARALLEL SYSTEMS', 0), line('request a single node and use a small', 2), line('shape, which suggests they prepare a run.', 3)]

  it('paints a quote that runs off the foot of a page on both pages', () => {
    const quote = 'Failed jobs are usually small, i.e., they request a single node and use a small shape'
    const [first, second] = placeAcross(foot, top, quote, toView, toView)!
    expect(first).toHaveLength(2)
    // "Failed" starts after "the procedure is repeated ten times. " on the foot's first line.
    expect(first[0]!.left).toBeCloseTo(50 + 37 * 5)
    expect(second).toHaveLength(2)
    expect(second[0]!.left).toBeCloseTo(50)
    expect(second[1]!.width).toBeCloseTo('shape'.length * 5)
  })

  it('splits between the pieces of a quote that leaves words out, and places nothing the second page lacks', () => {
    const key = (runs: TextRun[]) => quoteKey(runs.map((r) => r.str).join(' '))
    const pieces = quotePieces('Failed jobs are usually small ... use a small shape')
    expect(splitAcross(key(foot), key(top), pieces)).toEqual([['failedjobsareusuallysmall'], ['useasmallshape']])
    expect(placeAcross(foot, top, 'Failed jobs are usually small, i.e., they request two nodes', toView, toView)).toBeNull()
    expect(placeAcross(foot, top, 'a quote that is on neither page at all', toView, toView)).toBeNull()
  })
})

describe('quoteIn', () => {
  it('matches a quote inside a passage as the reader would', () => {
    expect(quoteIn('Memory Aperture load/store access moves a single cache line in about 600 ns.', 'load-store access moves')).toBe(true)
    expect(quoteIn('Memory Aperture load/store access', 'about 900 ns')).toBe(false)
  })

  it('holds a quote that leaves words out when every piece is there in order', () => {
    const text = 'Inference on a job only takes around 10 milliseconds. Such requirements are compatible with a small node.'
    expect(quoteIn(text, 'Inference on a job only takes around 10 milliseconds... Such requirements are compatible')).toBe(true)
    expect(quoteIn(text, 'Such requirements are compatible … Inference on a job')).toBe(false)
  })
})
