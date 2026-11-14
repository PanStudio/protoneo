import { describe, expect, it } from 'vitest'
import { toRunInfo, toSnapshot } from '../../../kernel/run/adapters'
import { toJob } from '../api'
import { jobWords } from '../format'
import { toWorksheet } from '../worksheet/api'
import { spreadText, type QueueItem } from './format'
import { cruxTally, mergePapers, ownership, paperAction, paperGlance, paperWhy, paperStatus, scoreSummary, signatureWords, stageSummary, stoppedWords, withPaperDetails, type PaperDetails } from './papers'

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

  it('keeps one current record for repeated uploads of the same source within a program', () => {
    const old = { ...job('old', 's1', '2026-01-01'), sourceIds: ['source'] }
    const latest = { ...job('new', 's2', '2026-02-01'), sourceIds: ['source'] }
    const elsewhere = { ...latest, jobId: 'other', programId: 'another' }
    const packet: QueueItem = { ...mergePapers([], [old])[0]!, next_action: { kind: 'open_paper', label: 'Open paper', href: '/review/jobs/old' } }
    expect(mergePapers([packet], [old, latest, elsewhere]).map((r) => r.job_id)).toEqual(['new', 'other'])
  })

  it('surfaces a paused run as needing the human, without pretending it is actively progressing', () => {
    const item = mergePapers([], [job('j', 's', '', 'paused')])[0]!
    expect(item).toMatchObject({ runStatus: 'paused', needs_you: true })
    expect(paperWhy(item)).toBe('You paused the panel')
  })

  it('says why a paper waits on you, under the action Home asks for', () => {
    const [agenda, review, running] = ['awaiting_human', 'completed', 'running'].map((s) => mergePapers([], [job('j', 's', '', s)])[0]!)
    expect(paperWhy(agenda!)).toBe('The panel has read it and waits for your agenda')
    expect(paperWhy(review!)).toBe('The panel has written its report')
    expect(paperWhy(running!)).toBeNull()
  })

  it('counts required, confirmed answers, as the workspace does', () => {
    const worksheet = toWorksheet({ fields: [
      { field_id: 'a', required: true, origin: 'you', confirmed: true },
      { field_id: 'b', required: true, origin: 'panel', confirmed: false, value: 'Draft' },
      { field_id: 'e', required: true, origin: 'panel', confirmed: true, value: 'Taken' },
      { field_id: 'c', required: true, origin: 'you', confirmed: false },
      { field_id: 'd', required: false, origin: 'you', confirmed: true },
    ] })
    expect(ownership(worksheet)).toEqual({ yours: 2, total: 4 })
  })

  it('shows an author a ready report, not a review waiting for them', () => {
    const author = mergePapers([], [job('j', 's', '')])[0]!
    expect(paperStatus(author)).toEqual({ status: 'completed', label: 'Report ready' })
    expect(stageSummary(author)).toBe('Stage 8 of 9 · Report ready')
    expect(author.needs_you).toBe(false)
    const reviewer = mergePapers([], [toJob({ job_id: 'r', submission_id: 's2', program_id: 'p', run_id: 'run_r', role: 'reviewer', run_status: 'completed', has_form: true })])[0]!
    expect(paperStatus(reviewer)).toEqual({ status: 'awaiting_human', label: 'Your review' })
    expect(reviewer.needs_you).toBe(true)
    // A reviewer on a program with no review form has no form to fill or sign: the report is theirs to read.
    const formless = mergePapers([], [toJob({ job_id: 'f', submission_id: 's3', program_id: 'p', run_id: 'run_f', role: 'reviewer', run_status: 'completed', has_form: false })])[0]!
    expect(formless).toMatchObject({ needs_you: false, next_action: { label: 'Read the report', href: '/review/jobs/f?tab=report' } })
    expect(paperStatus(formless)).toEqual({ status: 'completed', label: 'Report ready' })
    // A review the reviewer is through with leaves what waits on you, before any details load.
    const through = mergePapers([], [toJob({ job_id: 'r', submission_id: 's2', program_id: 'p', run_id: 'run_r', role: 'reviewer', run_status: 'completed', review_done: true, has_form: true })])[0]!
    expect(through).toMatchObject({ stage: 'exported', needs_you: false, next_action: { label: 'Open your review', href: '/review/jobs/r?tab=review' } })
    // A finished paper says what was done, not the step still to take.
    expect(stageSummary(through)).toBe('Stage 9 of 9 · Exported')
  })

  it('says why a stopped paper stopped: the run, a cancel, or the report', () => {
    const stopped = (o: Record<string, unknown>) => mergePapers([], [toJob({ job_id: 'x', submission_id: 's', program_id: 'p', run_id: 'run_x', ...o })])[0]!
    expect(stoppedWords(stopped({ run_status: 'failed', run_error: 'independent:quorum_failed (2 of 3 turns accepted, 3 needed)' }))).toBe('Stopped: 2 turns accepted, 3 needed')
    expect(stoppedWords(stopped({ run_status: 'cancelled' }))).toBe('Stopped: cancelled by you')
    expect(stoppedWords(stopped({ run_status: 'completed', report_error: 'template missing' }))).toBe('Stopped: the report failed')
  })

  it('says the same stop on the All reviews row as on Papers', () => {
    const stop = (o: Record<string, unknown>) => jobWords(toJob({ job_id: 'x', submission_id: 's', program_id: 'p', run_id: 'run_x', ...o }))
    expect(stop({ run_status: 'failed', run_error: 'independent:quorum_failed (2 of 3 turns accepted, 3 needed)' })).toEqual({ status: 'failed', label: 'Stopped: 2 turns accepted, 3 needed' })
    expect(stop({ run_status: 'cancelled' }).label).toBe('Stopped: cancelled by you')
    expect(stop({ run_status: 'completed', status: 'report_failed' }).label).toBe('Stopped: the report failed')
    expect(stop({ run_status: 'completed' }).label).toBe('Completed')
  })

  it('uses the worksheet for the next action and removes exported papers from Needs you', () => {
    const item = mergePapers([], [job('j', 's', '')])[0]!
    expect(paperAction(item)).toMatchObject({ label: 'Read the report', href: '/review/jobs/j?tab=report' })
    const record = details()
    record.worksheet = toWorksheet({ missing: ['a', 'b'] })
    expect(paperAction(item, record).label).toBe('Confirm 2 answers')
    record.worksheet = toWorksheet({ status: 'exported', missing: [] })
    const exported = withPaperDetails(item, record)
    expect(exported).toMatchObject({ stage: 'exported', needs_you: false })
    expect(paperAction(exported, record)).toMatchObject({ label: 'Open your review', href: '/review/jobs/j?tab=review' })
    record.worksheet = toWorksheet({ missing: [] })
    expect(paperAction(item, record).label).toBe('Sign the review')
    record.worksheet = toWorksheet({ missing: [], packet_key: 'k', approval: { at: '2026-01-01T00:00:00Z', current: false, counts: {} } })
    expect(paperAction(item, record).label).toBe('Sign again')
    record.worksheet = toWorksheet({ missing: [], packet_key: 'k', approval: { at: '2026-01-01T00:00:00Z', current: true, counts: {} } })
    expect(withPaperDetails(item, record).needs_you).toBe(item.needs_you)
    expect(paperAction(item, record).label).toBe('Export the form')
    // Without a venue form the signature is the last step: the signed review is the file.
    record.worksheet = toWorksheet({ missing: [], approval: { at: '2026-01-01T00:00:00Z', current: true, counts: {} } })
    expect(withPaperDetails(item, record)).toMatchObject({ stage: 'exported', needs_you: false })
  })

  it('counts a crux you ruled on as yours, not as open', () => {
    const record = details()
    expect(cruxTally(record)).toEqual({ open: 0, ruled: 0 })
    record.worksheet = toWorksheet({ cruxes: ['criterion:merit', 'claim:e1'], rulings: { 'criterion:merit': { side: 'higher', note: '', at: '' } } })
    expect(cruxTally(record)).toEqual({ open: 1, ruled: 1 })
  })

  it('plots actual numeric panel stances, never a distribution inferred from a spread', () => {
    const item = mergePapers([], [job('j', 's', '')])[0]!
    const summary = scoreSummary(item, details())
    expect(summary.values).toEqual([{ who: 'Technical', value: 4, series: 1 }])
    expect(summary.available).toBe(true)
    expect(scoreSummary(item).available).toBe(false)
  })

  it('says a signature on the row as the review bar does, and when it went stale', () => {
    const now = new Date('2026-03-10T12:00:00')
    const sheet = (approval: unknown) => toWorksheet({ status: 'ready', missing: [], fields: [], rulings: {}, cruxes: [], packet_key: null, approval })
    expect(signatureWords(sheet(null), now)).toBeNull()
    expect(signatureWords(null, now)).toBeNull()
    expect(signatureWords(sheet({ at: '2026-03-10T09:05:00', current: true, counts: {} }), now)).toEqual({ text: 'Signed today 09:05', current: true })
    expect(signatureWords(sheet({ at: '2026-03-09T09:05:00', current: true, counts: {} }), now)).toEqual({ text: 'Signed yesterday', current: true })
    expect(signatureWords(sheet({ at: '2026-03-09T09:05:00', current: false, counts: {} }), now)).toEqual({ text: 'Changed since you signed', current: false })
  })

  it('glances at what the Stage column does not say: the reading, a real split, when it moved', () => {
    const now = new Date('2026-03-10T12:00:00')
    const base = { ...mergePapers([], [job('j', 's', '')])[0]!, updated_at: '2026-03-09T09:00:00' }
    const reading = { criterion_id: 'm', title: 'Merit', value: 3, label: null, spread: 2, decided: false, scale_min: 1, scale_max: 5 }
    expect(paperGlance({ ...base, decisions: [reading] }, now)).toBe('Panel leans 3 of 5 for Merit, seats 2 points apart · moved yesterday')
    expect(paperGlance({ ...base, decisions: [{ ...reading, spread: 1, decided: true, label: '4. Accept: sound work' }] }, now)).toBe('Panel settled on 4. Accept for Merit · moved yesterday')
    // The stage, stopped or not, is the next column's to say; the glance does not repeat it.
    expect(paperGlance({ ...base, stage: 'panel', decisions: [] }, now)).toBe('Moved yesterday')
    const stopped = { ...base, stage: 'failed' as const, runStatus: 'failed', error: 'independent:quorum_failed (2 of 3 turns accepted, 3 needed)' }
    expect(paperGlance(stopped, now)).toBe('Moved yesterday')
    expect(paperGlance({ ...stopped, decisions: [reading] }, now)).toBe('Panel leans 3 of 5 for Merit, seats 2 points apart · moved yesterday')
    expect(paperGlance({ ...stopped, updated_at: '' }, now)).toBe('The panel left no reading')
    expect(paperGlance({ ...base, stage: 'panel', decisions: [], updated_at: '' }, now)).toBe('No reading from the panel yet')
  })

  it('offers a stopped panel a fresh start from its checked submission, not a dead record', () => {
    const [row] = mergePapers([], [job('j', 'sub_1', '2026-01-01', 'failed')])
    expect(row!.next_action).toEqual({ kind: 'start', label: 'Start again', href: '/review/new?program=p&submission=sub_1' })
    expect(paperAction(row!)).toEqual(row!.next_action)
    expect(mergePapers([], [job('c', 'sub_2', '2026-01-01', 'cancelled')])[0]!.next_action.label).toBe('Start again')
    // A library review has no submission to reopen, and a failed report is not a stopped panel.
    expect(mergePapers([], [job('l', '', '2026-01-01', 'failed')])[0]!.next_action.label).toBe('Open paper')
    const report = toJob({ job_id: 'r', submission_id: 'sub_3', program_id: 'p', run_id: 'run_r', title: 'r', created_at: '', run_status: 'completed', report_error: 'boom' })
    expect(mergePapers([], [report])[0]!.next_action.label).toBe('Open paper')
  })

  it('does not present a max-minus-min spread as a plus-or-minus interval', () => {
    expect(spreadText({ criterion_id: 'a', title: 'A', value: 3, label: null, spread: 2, decided: false, scale_min: 1, scale_max: 5 })).toBe('2 points')
  })
})
