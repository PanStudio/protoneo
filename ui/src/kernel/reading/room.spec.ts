import { describe, expect, it } from 'vitest'
import type { HeadingEntry, ObjectEntry } from '../source/adapters'
import { loadPlace, savePlace, stepHeading, stepObject } from './room'

const heads = ['h1', 'h2', 'h3'].map((span_id) => ({ span_id, title: span_id, depth: 1 }) as HeadingEntry)
const objects = [2, 4, 4, 7].map((page, i) => ({ page, label: `Figure ${i + 1}` }) as ObjectEntry)

describe('stepHeading', () => {
  it('moves one heading and stops at either end', () => {
    expect(stepHeading(heads, 'h2', 1)?.span_id).toBe('h3')
    expect(stepHeading(heads, 'h1', -1)).toBeNull()
    expect(stepHeading(heads, null, 1)?.span_id).toBe('h1')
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
