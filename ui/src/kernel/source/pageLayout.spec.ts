import { describe, expect, it } from 'vitest'
import { pageAt, pageTops, pageWindow } from './pageLayout'

const letter = { width: 612, height: 792 }

describe('page layout', () => {
  it('stacks pages of mixed sizes at the scale with the gap', () => {
    expect(pageTops([letter, { width: 792, height: 612 }, letter], 0.5, 10)).toEqual([0, 406, 722])
  })

  it('finds the page under a point, giving the gap to the page above it', () => {
    const tops = pageTops([letter, letter, letter], 1, 16)
    expect(pageAt(tops, -50)).toBe(1)
    expect(pageAt(tops, 0)).toBe(1)
    expect(pageAt(tops, 800)).toBe(1)
    expect(pageAt(tops, 808)).toBe(2)
    expect(pageAt(tops, 99_999)).toBe(3)
    expect(pageAt([], 10)).toBe(0)
  })

  it('mounts the pages in view and one more each side, clamped to the document', () => {
    const tops = pageTops(Array.from({ length: 40 }, () => letter), 1, 16)
    expect(pageWindow(tops, 0, 1000, 1)).toEqual({ from: 1, to: 3 })
    expect(pageWindow(tops, 808 * 20 + 5, 808 * 20 + 900, 1)).toEqual({ from: 20, to: 23 })
    expect(pageWindow(tops, 808 * 39, 808 * 39 + 900, 1)).toEqual({ from: 39, to: 40 })
    expect(pageWindow([], 0, 100, 1)).toEqual({ from: 1, to: 0 })
  })
})
