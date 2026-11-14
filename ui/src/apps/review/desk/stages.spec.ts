import { describe, expect, it } from 'vitest'
import { jobStages, nextAction, type StageInput } from './stages'

const turn = (phase: string, status: string, participantId = 'p_a') => ({ phase, status, participantId })
const base: StageInput = { runStatus: 'running', stopReason: null, turns: [], reportBuilding: false, reportReady: false, reviewer: true, sheet: null }
const state = (input: StageInput) => Object.fromEntries(jobStages(input).map((s) => [s.id, s.state]))

describe('jobStages', () => {
  it('judges a retried seat by its latest turn', () => {
    const turns = [{ ...turn('independent', 'failed', 'a'), stepIndex: 0 }, { ...turn('independent', 'accepted', 'b'), stepIndex: 0 }, { ...turn('independent', 'accepted', 'a'), stepIndex: 1 }]
    expect(state({ ...base, turns }).panel).toBe('done')
    expect(state({ ...base, turns: turns.slice(0, 2) }).panel).toBe('failed')
  })
  it('counts seats while the panel reads', () => {
    const stages = jobStages({ ...base, turns: [turn('independent', 'accepted', 'a'), turn('independent', 'running', 'b')] })
    expect(stages.find((s) => s.id === 'panel')).toMatchObject({ state: 'running', detail: '1 of 2 seats' })
    expect(stages.find((s) => s.id === 'agenda')!.state).toBe('queued')
  })

  it('waits for the reviewer at the gate and names the action', () => {
    const input = { ...base, turns: [turn('independent', 'accepted'), turn('gate', 'awaiting_human')] }
    expect(state(input).agenda).toBe('waiting')
    expect(nextAction(jobStages(input), null)).toEqual({ label: 'Pick the agenda', tab: 'agenda' })
    const second = jobStages({ ...input, gate: { at: 2, of: 2 } }).find((s) => s.id === 'agenda')
    expect(second!.detail).toBe('Agenda 2 of 2 · waiting for you')
  })

  it('asks for the answers still missing, then for the export', () => {
    const turns = [turn('independent', 'accepted'), turn('gate', 'accepted'), turn('debate', 'accepted'), turn('synthesize', 'accepted')]
    const draft = { ...base, runStatus: 'completed', turns, sheet: { status: 'draft' as const, mine: 6, required: 10 } }
    expect(state(draft).review).toBe('waiting')
    expect(nextAction(jobStages(draft), draft.sheet)).toEqual({ label: 'Confirm 4 answers', tab: 'review' })
    const ready = { ...draft, sheet: { status: 'ready' as const, mine: 10, required: 10 } }
    expect(nextAction(jobStages(ready), ready.sheet)?.label).toBe('Export the form')
    const done = { ...draft, sheet: { status: 'exported' as const, mine: 10, required: 10 } }
    expect(state(done).export).toBe('done')
    expect(nextAction(jobStages(done), done.sheet)).toBeNull()
  })

  it('leaves the stages alone when the panel is asked questions afterwards', () => {
    const turns = [turn('independent', 'accepted'), turn('gate', 'accepted'), turn('debate', 'accepted'), turn('synthesize', 'accepted')]
    const after = jobStages({ ...base, runStatus: 'completed', turns: [...turns, turn('probe', 'failed'), turn('probe', 'running', 'b')] })
    expect(after.find((s) => s.id === 'panel')).toMatchObject({ state: 'done', detail: '1 seat' })
  })

  it('marks an author export done once the report file is written', () => {
    const turns = [turn('independent', 'accepted'), turn('synthesize', 'accepted')]
    const author = { ...base, reviewer: false, runStatus: 'completed', turns, reportReady: true }
    expect(jobStages(author).slice(-2).map((s) => [s.label, s.state, s.detail])).toEqual([['Report', 'done', 'Written'], ['Download', 'queued', 'When you want it']])
    const exported = jobStages({ ...author, reportExported: true }).find((s) => s.id === 'export')
    expect(exported).toMatchObject({ state: 'done', detail: 'File written' })
    expect(state({ ...author, reportReady: false, reportExported: true }).export).toBe('queued')
  })

  it('keeps an agenda the chair set, even when the chair skipped the debate', () => {
    const turns = [turn('independent', 'accepted'), turn('gate', 'accepted', 'chair'), turn('synthesize', 'accepted')]
    const run = state({ ...base, runStatus: 'completed', turns })
    expect(run.agenda).toBe('done')
    expect(run.debate).toBe('skipped')
    expect(state({ ...base, runStatus: 'completed', turns: [turn('independent', 'accepted'), turn('synthesize', 'accepted')] }).agenda).toBe('skipped')
  })

  it('marks a skipped gate and a stopped run', () => {
    expect(state({ ...base, turns: [turn('independent', 'accepted'), turn('debate', 'running')] }).agenda).toBe('skipped')
    const failed = jobStages({ ...base, runStatus: 'failed', stopReason: 'Budget spent', turns: [turn('debate', 'running')] })
    expect(failed.find((s) => s.id === 'debate')).toMatchObject({ state: 'failed', detail: 'Budget spent' })
  })
})
