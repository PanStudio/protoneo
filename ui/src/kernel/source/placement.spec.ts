import { describe, expect, it } from 'vitest'
import type { SpanBox } from './highlight'
import type { SpanMark } from './layers'
import { gutterSide, placeMarks } from './placement'

const PAGE = 612
const box = (spanId: string, seq: number, left: number, top: number, width: number, height = 40): SpanBox => ({ spanId, seq, left, top, width, height })
const mark = (id: string, spanId: string): SpanMark => ({ id, spanId, layer: 'l', shape: 'claim', color: 'var(--pn-accent)', label: id })
const options = { scale: 2, rowHeight: 20, maxVisible: 3 }

describe('gutterSide', () => {
  it('marks a left column left, a right column right and a full-width span right', () => {
    expect(gutterSide(box('l', 1, 54, 0, 240), PAGE)).toBe('left')
    expect(gutterSide(box('r', 2, 318, 0, 240), PAGE)).toBe('right')
    expect(gutterSide(box('f', 3, 54, 0, 504), PAGE)).toBe('right')
  })
})

describe('placeMarks', () => {
  it('puts each row at its span height in the nearer gutter and drops marks on spans not on the page', () => {
    const rows = placeMarks([mark('m1', 'l'), mark('m2', 'r'), mark('gone', 'other')], [box('l', 1, 54, 100, 240), box('r', 2, 318, 150, 240)], PAGE, options)
    expect(rows.map((r) => [r.spanId, r.side, r.top])).toEqual([['l', 'left', 200], ['r', 'right', 300]])
  })

  it('slides a crowded row down on its own side only', () => {
    const boxes = [box('a', 1, 54, 100, 240), box('b', 2, 54, 102, 240), box('c', 3, 318, 102, 240)]
    const rows = placeMarks([mark('1', 'a'), mark('2', 'b'), mark('3', 'c')], boxes, PAGE, options)
    expect(rows.map((r) => r.top)).toEqual([200, 220, 204])
  })

  it('overflows past the limit, keeping the +n inside the limit', () => {
    const three = ['1', '2', '3'].map((id) => mark(id, 'a'))
    const five = [...three, mark('4', 'a'), mark('5', 'a')]
    const boxes = [box('a', 1, 54, 0, 240)]
    expect(placeMarks(three, boxes, PAGE, options)[0]).toMatchObject({ visible: three, overflow: [] })
    expect(placeMarks(five, boxes, PAGE, options)[0]).toMatchObject({ visible: five.slice(0, 2), overflow: five.slice(2) })
  })
})
