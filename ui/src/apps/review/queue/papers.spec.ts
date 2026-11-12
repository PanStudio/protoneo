import { describe, expect, it } from 'vitest'
import { toRunInfo, toSnapshot } from '../../../kernel/run/adapters'
import { toJob } from '../api'
import { toWorksheet } from '../worksheet/api'
import { spreadText, type QueueItem } from './format'
import { mergePapers, ownership, paperAction, scoreSummary, withPaperDetails, type PaperDetails } from './papers'

const job = (id: string, submission: string, created: string, status = 'completed') => toJob({
  job_id: id, submission_id: submission, program_id: 'p', run_id: `run_${id}`,
  title: id, created_at: created, run_status: status,
})
const details = (): PaperDetails => ({
  run: toRunInfo({ spec: {
    criteria: [{ criterion_id: 'merit', title: 'Merit', scale: { kind: 'ordinal', min: 1, max: 5 } }],
    participants: [{ participant_id: 'seat', role: 'Technical', kind: 'ai' }, { participant_id: 'human', role: 'Chair', kind: 'human' }],
  } }),
  state: toSnapshot({ stances: { merit: { seat: { value: 4 }, human: { value: 2 }, ghost: { value: 5 } } } }),
  worksheet: toWorksheet({ fields: [], missing: [] }),
})

describe('Papers records', () => {
  it('shows ordinary intake jobs without requiring packet programs and keeps the latest job per paper', () => {
    const rows = mergePapers([], [job('old', 's', '2026-01-01', 'running'), job('new', 's', '2026-02-01', 'running'), job('waiting', 't', '2026-01-01', 'awaiting_human')])
    expect(rows.map((r) => r.job_id)).toEqual(['waiting', 'new'])
    expect(rows[1]!.next_action.href).toBe('/review/jobs/new')
    expect(rows.every((r) => !r.packet)).toBe(true)
  })

  it('keeps packet actions without duplicating a paper that also has a job', () => {
    const record = job('j', 's', '2026-01-01')
    const packet: QueueItem = {
      ...mergePapers([], [record])[0]!, packet_key: 'paper-1', stage: 'ready',
      next_action: { kind: 'start', label: 'Start panel', href: null },
    }
    const rows = mergePapers([packet], [record])
    expect(rows).toHaveLength(1)
    expect(rows[0]).toMatchObject({ packet: true, runId: 'run_j', next_action: packet.next_action })
  })

  it('counts only required, confirmed human-owned answers', () => {
    const worksheet = toWorksheet({ fields: [
      { field_id: 'a', required: true, origin: 'you', confirmed: true },
      { field_id: 'b', required: true, origin: 'panel', confirmed: false, value: 'Draft' },
      { field_id: 'c', required: true, origin: 'you', confirmed: false },
      { field_id: 'd', required: false, origin: 'you', confirmed: true },
    ] })
    expect(ownership(worksheet)).toEqual({ yours: 1, total: 3 })
  })

  it('uses the worksheet for the next action and removes exported papers from Needs you', () => {
    const item = mergePapers([], [job('j', 's', '')])[0]!
    const record = details()
    record.worksheet = toWorksheet({ missing: ['a', 'b'] })
    expect(paperAction(item, record).label).toBe('Confirm 2 answers')
    record.worksheet = toWorksheet({ status: 'exported', missing: [] })
    const exported = withPaperDetails(item, record)
    expect(exported).toMatchObject({ stage: 'exported', needs_you: false })
    expect(paperAction(exported, record)).toMatchObject({ label: 'Export the form', href: '/review/jobs/j?tab=review' })
  })

  it('plots actual numeric panel stances, never a distribution inferred from a spread', () => {
    const item = mergePapers([], [job('j', 's', '')])[0]!
    const summary = scoreSummary(item, details())
    expect(summary.values).toEqual([{ who: 'Technical', value: 4, series: 1 }])
    expect(summary.available).toBe(true)
    expect(scoreSummary(item).available).toBe(false)
  })

  it('does not present a max-minus-min spread as a plus-or-minus interval', () => {
    expect(spreadText({ criterion_id: 'a', title: 'A', value: 3, label: null, spread: 2, decided: false, scale_min: 1, scale_max: 5 })).toBe('2 points')
  })
})
