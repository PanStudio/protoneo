import { describe, expect, it } from 'vitest'
import { spreadWords } from './spread'

describe('spreadWords', () => {
  it('writes a numeric spread in the points of the scale', () => {
    expect(spreadWords([4, 2, 3, null])).toBe('spread 2')
    expect(spreadWords([3.5, 3])).toBe('spread 0.5')
    expect(spreadWords([3, 3])).toBe('spread 0')
  })

  it('names a split on scales without points', () => {
    expect(spreadWords([true, false, true])).toBe('yes/no split')
    expect(spreadWords(['A', 'B', 'A'])).toBe('split')
    expect(spreadWords([true, true])).toBeNull()
  })

  it('says nothing for fewer than two positions', () => {
    expect(spreadWords([4, null])).toBeNull()
    expect(spreadWords([])).toBeNull()
  })
})
