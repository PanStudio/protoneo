import { describe, expect, it } from 'vitest'
import { formatDuration, formatWhen } from './status'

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

describe('formatWhen', () => {
  const now = new Date(2026, 10, 14, 9, 30)
  it('says the time today, yesterday, and the day before that', () => {
    const today = new Date(2026, 10, 14, 7, 5)
    const older = new Date(2026, 8, 22, 18, 0)
    expect(formatWhen(today.toISOString(), now)).toBe(`Today ${today.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })}`)
    expect(formatWhen(new Date(2026, 10, 13, 23, 59).toISOString(), now)).toBe('Yesterday')
    expect(formatWhen(older.toISOString(), now)).toBe(older.toLocaleDateString([], { day: 'numeric', month: 'short' }))
    expect(formatWhen(older.toISOString(), now)).toBe(older.toLocaleDateString([], { day: 'numeric', month: 'short' }))
  })
})
