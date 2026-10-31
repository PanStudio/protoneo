import { describe, expect, it } from 'vitest'
import { flagView, toEnsemble } from './model'

describe('ensemble flags', () => {
  const e = toEnsemble({
    ensemble_id: 'ens_1',
    status: 'completed',
    run_ids: ['r1', 'r2', 'r3'],
    aggregates: [{ criterion_id: 'q1', values: [1, null, 5], median: 3, iqr: 2, agreement: 0.25, alpha: null }],
    flags: ['panel_failed:r2', 'low_agreement:q1', 'something_new'],
  })
  const titles = { q1: 'Soundness' }
  const agreement = (cid: string) => e.aggregates.find((a) => a.criterionId === cid)?.agreement ?? null

  it('names the failed panel by position and the split criterion by title', () => {
    const views = e.flags.map((f) => flagView(f, e.runIds, titles, agreement))
    expect(views.map((v) => v.tone)).toEqual(['bad', 'signal', 'muted'])
    expect(views[0]!.text).toMatch(/^Panel 2 failed\./)
    expect(views[0]!.runId).toBe('r2')
    expect(views[1]!.text).toMatch(/^The panels disagree on Soundness \(agreement 0\.25, below 0\.5\)\./)
    expect(views[2]!.text).toBe('something new')
  })
})
