import { describe, expect, it } from 'vitest'
import { fullLabel, shortLabel } from './label'

describe('scale label heads', () => {
  it('keeps the head before the first colon', () => {
    expect(shortLabel('3. BORDERLINE:  This paper makes reasonable contributions: more')).toBe('3. BORDERLINE')
  })

  it('keeps a label without a colon whole, with spaces collapsed', () => {
    expect(shortLabel('1.  Needs   work')).toBe('1. Needs work')
    expect(shortLabel(': starts with a colon')).toBe(': starts with a colon')
    expect(fullLabel(' a \n b ')).toBe('a b')
  })
})
