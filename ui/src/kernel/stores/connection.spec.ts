import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../api/client'
import { kernelServicesKey } from '../services'
import { useConnectionStore } from './connection'

const Empty = defineComponent({ render: () => null })

describe('useConnectionStore', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('asks /health on a widening interval while out of touch, and counts the return', async () => {
    let up = false
    const get = vi.fn(async () => {
      if (up) connection.reached()
      else throw new Error('down')
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const connection = app.runWithContext(() => useConnectionStore())

    connection.unreachable()
    connection.unreachable()
    expect(connection.lost).toBe(true)
    await vi.advanceTimersByTimeAsync(2000)
    expect(get).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(3999)
    expect(get).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(get).toHaveBeenCalledTimes(2)

    up = true
    await connection.retry()
    expect(connection.lost).toBe(false)
    expect(connection.epoch).toBe(1)
    await vi.advanceTimersByTimeAsync(60000)
    expect(get).toHaveBeenCalledTimes(3)
  })
})
