import { describe, expect, it, vi } from 'vitest'

const rows = vi.hoisted(() => {
  const row = (submission_id: string, stage: string, job_id: string | null) => ({
    submission_id, stage, job_id, title: `Paper ${submission_id}`, updated_at: '2026-01-01T00:00:00Z',
    next_action: { kind: 'open_paper', label: 'Open paper', href: job_id ? `/review/jobs/${job_id}` : null },
  })
  return [row('s1', 'panel', 'j1'), row('s2', 'drafting', 'j2'), row('s3', 'your_review', 'j3')]
})
vi.mock('./review/queue/store', () => ({ useQueueStore: () => ({ papers: async () => rows }) }))

import { apps } from './apps'

describe('the review app', () => {
  it('counts a report being written as machine work, linked to its job', async () => {
    const review = apps.find((a) => a.name === 'review')!
    expect(await review.working!()).toEqual([
      { id: 'report:s2', title: 'Writing the report on Paper s2', to: '/review/jobs/j2', since: null },
    ])
  })
})
