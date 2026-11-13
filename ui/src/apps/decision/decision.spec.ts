import { describe, expect, it } from 'vitest'
import type { RunInfo } from '../../kernel/run/adapters'
import { checkOptions } from './api'
import { decisionsWaiting } from './lanes'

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

describe('decisionsWaiting', () => {
  it('lists answers first, then completed panels with no choice yet', () => {
    const run = (runId: string, status: RunInfo['status'], createdAt: string): RunInfo => ({
      runId, app: 'decision', title: `ADR ${runId}`, status, stopReason: null, error: null, createdAt, startedAt: null, finishedAt: null,
      criteria: [], participants: [], usage: {}, summary: {}, lineup: null, meta: {}, protocolPhases: [],
    })
    const chosen = new Set(['done'])
    const waiting = decisionsWaiting(
      [run('choose', 'completed', '2025-01-01'), run('done', 'completed', '2025-01-01'), run('busy', 'running', '2025-01-01'), run('answer', 'awaiting_human', '2025-01-02')],
      (id) => (chosen.has(id) ? { option: 'A', at: '' } : null),
    )
    expect(waiting.map((w) => [w.id, w.action])).toEqual([['answer', 'Answer the panel'], ['choose', 'Choose the option']])
    expect(waiting[0]).toMatchObject({ title: 'ADR answer', to: '/decision/runs/answer' })
  })
})
