import { describe, expect, it } from 'vitest'
import { citationSummary, unsupportedNumbers, verifyState } from './verify'

describe('quote check words', () => {
  it('keeps a match quiet and names every other state', () => {
    expect(verifyState('verified')).toMatchObject({ key: 'match', quiet: true })
    expect(verifyState('unverified')?.word).toBe('Quote not in the source')
    expect(verifyState('unverified', [], 'document')?.word).toBe('Quote not in the document')
    expect(verifyState('mystery')).toBeNull()
  })

  it('shows numbers the quote does not contain on a partial match', () => {
    const numbers = unsupportedNumbers({ unsupported_numbers: ['42%', 7, '3.1'] })
    expect(numbers).toEqual(['42%', '3.1'])
    const state = verifyState('partially_verified', numbers)
    expect(state?.word).toBe('Number not in the quote')
    expect(state?.detail).toContain('42%, 3.1')
    expect(verifyState('contradicted', numbers)?.key).toBe('contradicted')
  })

  it('summarizes checked quotes and counts the unmatched', () => {
    expect(citationSummary(['verified', 'verified', 'uncited']).text).toBe('2 of 2 quotes match the source')
    expect(citationSummary(['verified', 'unverified', 'not_checked'])).toMatchObject({ matched: 1, total: 2, unmatched: 1 })
    expect(citationSummary(['verified']).text).toBe('The quote matches the source')
    expect(citationSummary(['unverified', 'uncited'], 'paper').text).toBe('The quote does not match the paper')
  })
})
