import { describe, expect, it } from 'vitest'
import { formatDuration } from './status'

describe('formatDuration', () => {
  it('reads a whole minute or hour as one', () => {
    expect(formatDuration(360)).toBe('6 min')
    expect(formatDuration(7200)).toBe('2 h')
  })

  it('keeps the remainder otherwise', () => {
    expect(formatDuration(42)).toBe('42 s')
    expect(formatDuration(95)).toBe('1 min 35 s')
    expect(formatDuration(3900)).toBe('1 h 5 min')
  })
})
