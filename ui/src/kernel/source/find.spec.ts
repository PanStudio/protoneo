import { describe, expect, it } from 'vitest'
import type { Span } from './adapters'
import { excerpt, findIn } from './find'

const span = (seq: number, text: string): Span => ({
  spanId: `s${seq}`,
  seq,
  kind: 'paragraph',
  text,
  locator: { page: 1, bbox: null, charStart: null, charEnd: null, file: null, lineStart: null, lineEnd: null, sectionPath: [] },
})

const show = (parts: { text: string; hit: boolean }[]) => parts.map((p) => (p.hit ? `[${p.text}]` : p.text)).join('')

describe('findIn', () => {
  const spans = [
    span(1, 'Tail Latency grows with load.'),
    span(2, 'Nothing here.'),
    span(3, 'The e\uFB03cient   tail\nlatency path, and latency again.'),
    span(4, 'Latency, but no t-a-i-l.'),
  ]

  it('keeps reading order and asks for every word, folding case, ligatures and spaces', () => {
    expect(findIn(spans, 'tail  LATENCY').map((f) => f.span.seq)).toEqual([1, 3])
    expect(findIn(spans, 'efficient').map((f) => f.span.seq)).toEqual([3])
  })

  it('hands back the words as the passage sets them', () => {
    expect(findIn(spans, 'tail latency').map((f) => f.quote)).toEqual(['Tail Latency', 'tail\nlatency'])
    expect(findIn(spans, 'efficient')[0]!.quote).toBe('e\uFB03cient')
  })

  it('falls back to the longest word when the words are apart', () => {
    expect(findIn(spans, 'path efficient')[0]!.quote).toBe('e\uFB03cient')
  })

  it('looks nothing up for less than two letters', () => {
    expect(findIn(spans, ' a ')).toEqual([])
  })
})

describe('excerpt', () => {
  it('marks every word and cuts long passages at word edges around the find', () => {
    const long = span(1, `${'word '.repeat(30)}the tail latency ${'more '.repeat(60)}`)
    const text = show(excerpt(findIn([long], 'tail latency')[0]!, 'tail latency'))
    expect(text.startsWith('…word')).toBe(true)
    expect(text).toContain('the [tail] [latency] more')
    expect(text.endsWith('…')).toBe(true)
  })

  it('drops a heading mark and a figure label', () => {
    expect(show(excerpt(findIn([span(1, '## II. Latency')], 'latency')[0]!, 'latency'))).toBe('II. [Latency]')
    expect(show(excerpt(findIn([span(1, '[Figure description] A latency plot')], 'plot')[0]!, 'plot'))).toBe('A latency [plot]')
  })
})
