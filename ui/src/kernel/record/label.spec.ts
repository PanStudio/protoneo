import { describe, expect, it } from 'vitest'
import { besideCell, cellLabel, fullLabel, labelBody, quietCaps, shortLabel } from './label'

describe('scale label heads', () => {
  it('keeps the head before the first colon', () => {
    expect(shortLabel('3. BORDERLINE:  This paper makes reasonable contributions: more')).toBe('3. BORDERLINE')
  })

  it('keeps a label without a colon whole, with spaces collapsed', () => {
    expect(shortLabel('1.  Needs   work')).toBe('1. Needs work')
    expect(shortLabel(': starts with a colon')).toBe(': starts with a colon')
    expect(fullLabel(' a \n b ')).toBe('a b')
  })

  it('drops the number a score cell already shows, and keeps the body after the head', () => {
    expect(besideCell('4. WEAK ACCEPT', 4)).toBe('WEAK ACCEPT')
    expect(besideCell('4. WEAK ACCEPT', 3)).toBe('4. WEAK ACCEPT')
    expect(besideCell('2023 results', 2023)).toBe('2023 results')
    expect(labelBody('4. WEAK ACCEPT: New insights: minor revision.')).toBe('New insights: minor revision.')
    expect(labelBody('Accept')).toBe('')
  })

  it('sets a label in capitals in sentence case and leaves mixed case alone', () => {
    expect(quietCaps('4. WEAK ACCEPT')).toBe('4. Weak accept')
    expect(quietCaps('STRONG REJECT')).toBe('Strong reject')
    expect(quietCaps('Uses MPI well')).toBe('Uses MPI well')
    expect(quietCaps('3')).toBe('3')
  })

  it('reads a decision beside its cell as the words alone, quietly', () => {
    expect(cellLabel('2. BORDERLINE: The paper could go either way.', 2)).toBe('Borderline')
    expect(cellLabel('4. WEAK ACCEPT', 3)).toBe('4. Weak accept')
    expect(cellLabel('Weak reject', 2)).toBe('Weak reject')
  })
})
