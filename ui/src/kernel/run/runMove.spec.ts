import { describe, expect, it } from 'vitest'
import { runMove, type RunMoveInput } from './runMove'

const base: RunMoveInput = {
  status: 'completed',
  waiting: [],
  phaseNow: null,
  stoppedAt: '',
  words: {},
  turns: 7,
  quotes: { verified: 70, checked: 72 },
  completedNote: '',
}

describe('runMove', () => {
  it('makes a turn waiting on you the move, even while the run is live', () => {
    const m = runMove({ ...base, status: 'awaiting_human', waiting: [{ title: "Approve the chair's gate", step: 'Step 2' }] })
    expect(m).toMatchObject({ state: 'waiting', title: "Approve the chair's gate", step: 'Step 2', act: { to: 'answer' } })
    expect(runMove({ ...base, status: 'running', waiting: [{ title: 'a', step: null }, { title: 'b', step: null }] })?.title).toBe('Answer 2 turns waiting on you')
  })

  it('gives a finished run its count and points at the ledger', () => {
    expect(runMove(base)).toMatchObject({ state: 'done', title: '7 turns came back, 70 of 72 quotes match the source', act: { to: 'record' } })
    expect(runMove({ ...base, turns: 1, quotes: { verified: 0, checked: 0 } })?.title).toBe('1 turn came back')
  })

  it('leads a stopped run with the reason and where it stopped', () => {
    const m = runMove({ ...base, status: 'failed', stoppedAt: 'In step 1, independent', words: { label: 'Stopped: 4 of 5 turns came back', sentence: 'The independent phase needed 5 accepted turns and got 4, so the run stopped.' } })
    expect(m).toMatchObject({ state: 'blocked', step: 'In step 1, independent', title: 'The independent phase needed 5 accepted turns and got 4, so the run stopped.' })
  })

  it('hands a live run to the machines and claims nothing before the run loads', () => {
    expect(runMove({ ...base, status: 'running', phaseNow: { index: 2, total: 3, name: 'debate' } })).toMatchObject({ state: 'working', step: 'Step 2 of 3', act: null })
    expect(runMove({ ...base, status: null })).toBeNull()
  })
})
