import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import type { Job } from '../api'
import type { Worksheet } from '../worksheet/api'
import { useJob, type JobReads } from './useJob'

const job = (jobId: string, over: Partial<Job> = {}): Job =>
  ({ jobId, role: 'chair', runId: `run_${jobId}`, title: jobId, status: 'completed', runStatus: 'completed', reports: [], ...over }) as Job
const gone = () => new ApiError({ type: 'about:blank', title: 'Not found', status: 404 })
const sheet: Worksheet = { status: 'draft', packetKey: null, fields: [{ fieldId: 'f', required: true }] as Worksheet['fields'], missing: [], blocks: [], rulings: {}, checked: [], approval: null, export: null, cruxes: [] }

function open(jobs: Record<string, () => Promise<Job>>, worksheet: JobReads['worksheet'] = async () => sheet) {
  const id = ref(Object.keys(jobs)[0]!)
  const reset = vi.fn()
  const scope = effectScope()
  const state = scope.run(() => useJob(() => id.value, { job: (j) => jobs[j]!(), worksheet }, { reset }))!
  return { id, state, reset, scope }
}

const settle = async () => {
  for (let i = 0; i < 5; i++) await nextTick()
}

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('useJob', () => {
  it('forgets a missing job when the page moves to one that exists', async () => {
    const { id, state, reset } = open({ lost: () => Promise.reject(gone()), found: async () => job('found') })
    await settle()
    expect(state.missing.value).toBe(true)

    id.value = 'found'
    await settle()
    expect(reset).toHaveBeenCalledOnce()
    expect(state.missing.value).toBe(false)
    expect(state.failure.value).toBeNull()
    expect(state.job.value?.jobId).toBe('found')
  })

  it('does not carry the last job’s review form over', async () => {
    const { id, state } = open({ mine: async () => job('mine', { role: 'reviewer' }), theirs: async () => job('theirs') })
    await settle()
    expect(state.sheet.value).toEqual({ status: 'draft', required: 1, mine: 1 })

    id.value = 'theirs'
    await settle()
    expect(state.sheet.value).toBeNull()
    expect(state.sheetRead.value).toBe(true)
  })

  it('drops a read of the last job that lands after the move', async () => {
    let land!: (j: Job) => void
    const { id, state } = open({ slow: () => new Promise((r) => (land = r)), next: async () => job('next') })
    id.value = 'next'
    await settle()
    land(job('slow'))
    await settle()
    expect(state.job.value?.jobId).toBe('next')
  })

  it('clears a failure once a later read of the same job succeeds', async () => {
    let calls = 0
    const { state, scope } = open({ flaky: async () => (++calls === 1 ? Promise.reject(new Error('offline')) : job('flaky', { runStatus: 'running' })) })
    await settle()
    expect(state.failure.value).toBe('Error: offline')
    await vi.advanceTimersByTimeAsync(3000)
    expect(state.failure.value).toBeNull()
    expect(state.missing.value).toBe(false)
    scope.stop()
  })

  it('re-reads on a report event only while the job still moves', async () => {
    let calls = 0
    let status: Job['status'] = 'completed'
    const { state, scope } = open({ j: async () => (calls++, job('j', { status })) })
    await settle()
    expect(state.settled.value).toBe(true)
    state.heard()
    await settle()
    expect(calls).toBe(1)

    status = 'reporting'
    await state.refresh()
    state.heard()
    await settle()
    expect(calls).toBe(3)
    scope.stop()
  })
})
