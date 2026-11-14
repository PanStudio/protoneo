import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import type { PaperAnalysis } from '../api'
import { backoff, usePaperAnalysis } from './useFacts'

const reads = vi.hoisted(() => ({ analysis: vi.fn(), reconnect: [] as (() => unknown)[] }))
vi.mock('../store', () => ({ useReviewStore: () => ({ analysis: reads.analysis }) }))
vi.mock('../intake/submissions', () => ({ useIntakeStore: () => ({}) }))
vi.mock('../../../kernel/stores/connection', () => ({ useOnReconnect: (read: () => unknown) => reads.reconnect.push(read) }))

const failing = (status: number) => new ApiError({ type: 'about:blank', title: 'Server error', status, detail: 'scripted' })
const done = { status: 'done', nodes: [], stages: [] } as unknown as PaperAnalysis

function open(id = 'src_a') {
  const sourceId = ref<string | null>(id)
  const scope = effectScope()
  const state = scope.run(() => usePaperAnalysis(() => sourceId.value))!
  return { sourceId, state, scope }
}

const settle = async () => {
  for (let i = 0; i < 5; i++) await nextTick()
}

beforeEach(() => {
  vi.useFakeTimers()
  reads.analysis.mockReset()
  reads.reconnect.length = 0
})
afterEach(() => vi.useRealTimers())

describe('usePaperAnalysis', () => {
  it('tries a failed read again on a widening wait, says so, and clears the failure when it passes', async () => {
    reads.analysis.mockRejectedValueOnce(failing(500)).mockRejectedValueOnce(failing(503)).mockResolvedValue(done)
    const { state, scope } = open()
    await settle()
    expect(state.error.value).toBe('scripted. Trying again on its own.')
    expect(reads.analysis).toHaveBeenCalledTimes(1)

    await vi.advanceTimersByTimeAsync(backoff(1))
    expect(reads.analysis).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(backoff(2) - 1)
    expect(reads.analysis).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(1)
    expect(reads.analysis).toHaveBeenCalledTimes(3)
    expect(state.error.value).toBeNull()
    expect(state.analysis.value).toBe(done)

    await vi.advanceTimersByTimeAsync(120_000)
    expect(reads.analysis).toHaveBeenCalledTimes(3)
    scope.stop()
  })

  it('does not ask again for a read the server refused, until the connection returns', async () => {
    reads.analysis.mockRejectedValueOnce(failing(404)).mockResolvedValue(done)
    const { state, scope } = open()
    await settle()
    expect(state.error.value).toBe('scripted')
    await vi.advanceTimersByTimeAsync(120_000)
    expect(reads.analysis).toHaveBeenCalledTimes(1)

    reads.reconnect.forEach((read) => read())
    await settle()
    expect(reads.analysis).toHaveBeenCalledTimes(2)
    expect(state.error.value).toBeNull()
    scope.stop()
  })

  it('stops trying once its owner is gone', async () => {
    reads.analysis.mockRejectedValue(failing(500))
    const { scope } = open()
    await settle()
    scope.stop()
    await vi.advanceTimersByTimeAsync(120_000)
    expect(reads.analysis).toHaveBeenCalledTimes(1)
  })
})
