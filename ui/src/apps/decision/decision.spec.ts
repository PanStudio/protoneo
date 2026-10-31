import { describe, expect, it } from 'vitest'
import { checkOptions } from './api'

describe('checkOptions', () => {
  it('blocks a launch the server would refuse', () => {
    const one = checkOptions([{ optionId: 'A', label: 'Postgres' }, { optionId: '', label: '' }])
    expect(one.overall).toBe('A decision needs at least two options.')
    expect(one.rows[1]).toMatch(/short ID/)

    const dup = checkOptions([{ optionId: 'a', label: '' }, { optionId: 'A', label: '' }, { optionId: 'B c', label: '' }])
    expect(dup.rows).toEqual([null, 'Same ID as option 1.', 'Use letters, digits, _ or - only, at most 40.'])
    expect(dup.overall).toBeNull()

    expect(checkOptions([{ optionId: 'A', label: '' }, { optionId: 'B', label: 'Managed log' }])).toEqual({ rows: [null, null], overall: null })
  })
})
