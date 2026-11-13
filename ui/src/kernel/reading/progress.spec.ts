import { afterEach, describe, expect, it, vi } from 'vitest'
import { fromRanges, markRead, pageDwell, progressOf, runsOf, toRanges } from './progress'

describe('page ranges', () => {
  it('round-trip and ignore junk', () => {
    expect(toRanges([7, 1, 2, 3, 4, 2])).toBe('1-4,7')
    expect([...fromRanges('1-4,7,x,0-1', 5)]).toEqual([1, 2, 3, 4])
    expect(runsOf(new Set([1, 2, 3, 4, 7]))).toEqual([[1, 4], [7, 7]])
  })
})

describe('markRead', () => {
  it('adds pages within the document and starts over when it changes length', () => {
    markRead('a', 10, 1, 3)
    markRead('a', 10, 9, 12)
    expect(progressOf('a')).toMatchObject({ pages: 10, share: 0.5 })
    expect(JSON.parse(localStorage.getItem('protoneo.reading.progress')!).a).toEqual({ pages: 10, read: '1-3,9-10' })
    markRead('a', 12, 5)
    expect([...progressOf('a')!.read]).toEqual([5])
  })
})

describe('pageDwell', () => {
  afterEach(() => vi.useRealTimers())

  it('counts a page the reader stays on, and the rest at the end', () => {
    vi.useFakeTimers()
    const dwell = pageDwell(() => 'b', 3000)
    dwell.at({ page: 1, offset: 0, fraction: 0, pages: 6 })
    vi.advanceTimersByTime(1000)
    dwell.at({ page: 2, offset: 0, fraction: 0.2, pages: 6 })
    vi.advanceTimersByTime(2999)
    expect(progressOf('b')).toBeNull()
    dwell.at({ page: 2, offset: 40, fraction: 0.25, pages: 6 })
    vi.advanceTimersByTime(1)
    expect([...progressOf('b')!.read]).toEqual([2])
    dwell.at({ page: 4, offset: 0, fraction: 1, pages: 6 })
    vi.advanceTimersByTime(3000)
    expect(toRanges(progressOf('b')!.read)).toBe('2,4-6')
    dwell.at({ page: 5, offset: 0, fraction: 0.9, pages: 6 })
    dwell.stop()
    vi.advanceTimersByTime(5000)
    expect(toRanges(progressOf('b')!.read)).toBe('2,4-6')
  })
})
