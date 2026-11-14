import { describe, expect, it } from 'vitest'
import type { HeadingEntry, ObjectEntry } from '../source/adapters'
import type { SpanMark } from '../source/layers'
import { loadPlace, savePlace, stepHeading, stepMarked, stepObject, tickTask } from './room'

const heads = ['h1', 'h2', 'h3'].map((span_id) => ({ span_id, title: span_id, depth: 1 }) as HeadingEntry)
const objects = [2, 4, 4, 7].map((page, i) => ({ page, label: `Figure ${i + 1}` }) as ObjectEntry)

describe('stepHeading', () => {
  it('moves one heading and stops at either end', () => {
    expect(stepHeading(heads, 'h2', 1)?.span_id).toBe('h3')
    expect(stepHeading(heads, 'h1', -1)).toBeNull()
    expect(stepHeading(heads, null, 1)?.span_id).toBe('h1')
  })
})

describe('stepMarked', () => {
  const order = new Map(['a', 'b', 'c', 'd'].map((id, i) => [id, i]))
  const mark = (spanId: string, quote: string | null = null) => ({ id: `${spanId}:${quote}`, layer: 'panel', spanId, quote }) as SpanMark
  const marks = [mark('c'), mark('a'), mark('c', 'words'), mark('gone')]

  it('steps marked spans in reading order, one stop a span, the quoted mark first', () => {
    expect(stepMarked(marks, order, -0.5, 1)?.spanId).toBe('a')
    expect(stepMarked(marks, order, 0, 1)).toMatchObject({ spanId: 'c', quote: 'words' })
    expect(stepMarked(marks, order, 2, 1)).toBeNull()
    expect(stepMarked(marks, order, 2, -1)?.spanId).toBe('a')
    expect(stepMarked(marks, order, 1.5, -1)?.spanId).toBe('a')
  })
})

describe('stepObject', () => {
  it('goes by page, and by the last visit among objects on one page', () => {
    expect(stepObject(objects, 3, -1, 1)).toBe(1)
    expect(stepObject(objects, 4, 1, 1)).toBe(2)
    expect(stepObject(objects, 4, 2, -1)).toBe(1)
    expect(stepObject(objects, 4, 1, -1)).toBe(0)
    expect(stepObject(objects, 7, 3, 1)).toBeNull()
  })
})

describe('reading place', () => {
  it('round-trips and survives junk in storage', () => {
    localStorage.setItem('protoneo.reading.places', 'not json')
    expect(loadPlace('s1')).toBeNull()
    savePlace('s1', { page: 6, offset: 120.4 })
    expect(loadPlace('s1')).toEqual({ page: 6, offset: 120 })
  })
})

describe('tickTask', () => {
  it('flips only the nth box, counted in the note\'s order', () => {
    const body = 'Check Fig. 7.\n\n- [ ] ask for the variance\n- plain item\n  * [x] rerun at 64'
    expect(tickTask(body, 0)).toBe('Check Fig. 7.\n\n- [x] ask for the variance\n- plain item\n  * [x] rerun at 64')
    expect(tickTask(body, 1)).toBe('Check Fig. 7.\n\n- [ ] ask for the variance\n- plain item\n  * [ ] rerun at 64')
    expect(tickTask(body, 2)).toBe(body)
  })
})
