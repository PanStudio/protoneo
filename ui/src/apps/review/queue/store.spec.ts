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
