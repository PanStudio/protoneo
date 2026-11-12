import { describe, expect, it } from 'vitest'
import { toJob } from '../api'
import { compareDecisions, decisionsCsv } from './comparison'

describe('decision comparison and export', () => {
  it('sorts numeric and boolean decisions descending, text naturally, and missing values last', () => {
    expect([null, 2, 5, 1].sort(compareDecisions)).toEqual([5, 2, 1, null])
    expect([false, null, true].sort(compareDecisions)).toEqual([true, false, null])
    expect(['Item 10', 'Item 2', null].sort(compareDecisions)).toEqual(['Item 10', 'Item 2', null])
  })

  it('exports the displayed criterion order, quotes source titles, and preserves text as text in spreadsheets', () => {
    const job = toJob({ job_id: 'j', title: '=2+2,"quoted"\nsecond line', role: 'reviewer', decisions: [
      { criterion_id: 'b', title: 'B', value: -1 }, { criterion_id: 'a', title: 'A', value: true },
    ] })
    const csv = decisionsCsv([job], [{ id: 'a', title: 'A' }, { id: 'b', title: 'B' }])
    expect(csv).toContain('"title","role","A","B","label","job_id"\r\n')
    expect(csv).toContain(`"'=2+2,""quoted""\nsecond line","reviewer","true","-1"`)
  })
})
