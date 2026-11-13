import { describe, expect, it } from 'vitest'
import { stackCards } from './margin'

describe('stackCards', () => {
  it('keeps cards level with their span and pushes a crowded one down', () => {
    const at = stackCards(
      [
        { id: 'c', top: 500, height: 80 },
        { id: 'a', top: 100, height: 80 },
        { id: 'b', top: 120, height: 80 },
      ],
      8,
    )
    expect(at.get('a')).toBe(100)
    expect(at.get('b')).toBe(188)
    expect(at.get('c')).toBe(500)
  })
})
