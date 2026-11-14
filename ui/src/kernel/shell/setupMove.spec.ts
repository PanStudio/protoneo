import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../api/client'
import { kernelServicesKey } from '../services'
import { useSetupMove } from './setupMove'

describe('useSetupMove', () => {
  it('knows the steps from the readiness summary, without reading the model catalog', async () => {
    const get = vi.fn(async (path: string) => {
      if (path !== '/api/v1/readiness') return { items: [] }
      const role = { model_key: 'm', route: 'lab/m', thinking: false, family: 'qwen', context_window: 8192 }
      return {
        health: { status: 'ok', version: '0.3.0', gateway: { state: 'ok' } },
        lineups: { items: [{ name: 'lab', active: true, valid: true, error: null, roles: [{ role: 'panel.technical', ...role }] }] },
        providers: { endpoints: [], subscriptions: [] },
      }
    })
    let move: ReturnType<typeof useSetupMove> | null = null
    const app = createApp(defineComponent({ setup: () => ((move = useSetupMove()), () => null) }))
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia()).mount(document.createElement('div'))

    await vi.waitFor(() => expect(move?.known.value).toBe(true))

    expect(get.mock.calls.map(([path]) => path).sort()).toEqual(['/api/v1/readiness', '/api/v1/runs', '/api/v1/sources'])
    expect(move!.steps.value.find((s) => s.id === 'models')?.summary).toContain('8K context')
    app.unmount()
  })
})
