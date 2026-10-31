import { describe, expect, it } from 'vitest'
import { intakeState, type SubmissionView } from './submissions'

const view = (statuses: string[], compliance: boolean): SubmissionView => ({
  submission: { submission_id: 's', program_id: 'p', title: 't', source_ids: statuses.map((_, i) => `src${i}`), created_at: '' },
  sources: statuses.map((status, i) => ({ source_id: `src${i}`, title: `f${i}`, mime: 'text/plain', status })),
  compliance: compliance ? { program_id: 'p', source_ids: [], pages: null, words: 0, checks: [] } : null,
})

describe('intakeState', () => {
  it('waits for every source and for compliance before the panel may start', () => {
    expect(intakeState(view(['ready', 'parsing'], false))).toEqual({ kind: 'parsing', done: 1, total: 2 })
    expect(intakeState(view(['ready', 'ready'], false)).kind).toBe('parsing')
    expect(intakeState(view(['ready', 'ready'], true)).kind).toBe('ready')
  })

  it('reports a failed file even while others parse', () => {
    expect(intakeState(view(['failed', 'parsing'], false))).toEqual({ kind: 'failed', titles: ['f0'] })
  })
})
