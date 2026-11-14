import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../../../kernel/api/client'
import { kernelServicesKey } from '../../../kernel/services'
import { useQueueStore } from './store'

const Empty = defineComponent({ render: () => null })

const detail = (runId: string, worksheet: unknown) => ({
  run: { run_id: runId, status: 'completed', spec: { criteria: [], participants: [{ participant_id: 'seat', role: 'reviewer', kind: 'ai', capabilities: [] }] } },
  state: { as_of_seq: 3, stances: { merit: { seat: { event_id: 'e1', seq: 1, value: 4, confidence: null } } }, cruxes: [] },
  worksheet,
})

describe('useQueueStore.detailsMany', () => {
  it('reads every job once, then asks only for jobs not seen at their version', async () => {
    const get = vi.fn(async (_path: string, opts: { query: { job_id: string[] } }) => {
      const ids = opts.query.job_id
      return {
        details: Object.fromEntries(ids.filter((id) => id !== 'gone').map((id) => [id, detail(`run_${id}`, id === 'a' ? { status: 'draft', missing: ['f'], fields: [{ field_id: 'f', required: true, confirmed: false }] } : null)])),
        errors: ids.includes('gone') ? { gone: "no review job 'gone'" } : {},
      }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const queue = app.runWithContext(() => useQueueStore())

    const first = await queue.detailsMany(['a', 'b', 'gone'], { a: 'v1', b: undefined })
    expect(first.errors).toEqual({ gone: "no review job 'gone'" })
    expect(first.details.a!.run.participants.map((p) => p.participantId)).toEqual(['seat'])
    expect(first.details.a!.state.stances.seat!.merit!.value).toBe(4)
    expect(first.details.a!.worksheet!.missing).toEqual(['f'])
    expect(first.details.b!.worksheet).toBeNull()

    const again = await queue.detailsMany(['a', 'b'], { a: 'v1', b: undefined })
    expect(get).toHaveBeenLastCalledWith('/api/v1/apps/review/queue/details', { query: { job_id: ['b'] } })
    expect(again.details.a).toBe(first.details.a)

    await queue.detailsMany(['a'], { a: 'v2' })
    expect(get).toHaveBeenLastCalledWith('/api/v1/apps/review/queue/details', { query: { job_id: ['a'] } })
    expect(get).toHaveBeenCalledTimes(3)
  })
})

describe('useQueueStore.papers', () => {
  it('reads the rows, the jobs and the waiting list in one request', async () => {
    const program = { program_id: 'p1', name: 'Venue 26', kind: 'conference', status: 'active', packets_dir: '' }
    const next_action = { kind: 'open_review', label: 'Open your review', href: '/review/jobs/j1' }
    const item = { program_id: 'p1', submission_id: 's1', job_id: 'j1', title: 'A paper', track: '', stage: 'your_review', next_action, needs_you: true, updated_at: '2026-01-02T00:00:00Z' }
    const job = { job_id: 'j1', program_id: 'p1', submission_id: 's1', source_ids: ['src1'], run_id: 'r1', run_status: 'completed', created_at: '2026-01-01T00:00:00Z' }
    const get = vi.fn(async () => ({ programs: [{ program, counts: {}, items: [item] }], needs_you: [item], jobs: [job] }))
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const { apps } = await import('../../apps')
    const waiting = await apps.find((a) => a.name === 'review')!.waiting!()

    const [rows, jobs, listed] = await app.runWithContext(() => Promise.all([useQueueStore().papers(), useQueueStore().jobs(), waiting()]))

    expect(get.mock.calls).toEqual([['/api/v1/apps/review/queue/overview']])
    expect(jobs.map((j) => j.jobId)).toEqual(['j1'])
    expect(rows.map((r) => [r.job_id, r.runId])).toEqual([['j1', 'r1']])
    expect(listed.map((w) => w.where)).toEqual(['Venue 26'])
  })
})

describe('review commands', () => {
  it('offers each paper once, at its latest job, with its program and state in words', async () => {
    const program = { program_id: 'p1', name: 'Venue 26', kind: 'conference', status: 'active', packets_dir: '' }
    const job = (id: string, at: string, status: string) => ({ job_id: id, program_id: 'p1', submission_id: 's1', source_ids: ['src1'], run_id: `r_${id}`, run_status: status, created_at: at, title: 'A paper' })
    const get = vi.fn(async (path: string) => path.endsWith('/programs')
      ? { items: [program] }
      : { programs: [], needs_you: [], jobs: [job('old', '2026-01-01T00:00:00Z', 'completed'), job('new', '2026-01-02T00:00:00Z', 'cancelled')] })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const { apps } = await import('../../apps')
    const commands = await app.runWithContext(() => apps.find((a) => a.name === 'review')!.commands!())

    const papers = commands.filter((c) => c.group === 'Papers')
    expect(papers.map((c) => [c.to, c.detail])).toEqual([['/review/jobs/new', 'Venue 26 · Stopped: cancelled by you']])
  })
})
