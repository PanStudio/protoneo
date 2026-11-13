import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../api/client'
import { kernelServicesKey } from '../services'
import { nodesOf } from '../settings/adapters'
import { useSystemStore } from './system'

const Empty = defineComponent({ render: () => null })

describe('useSystemStore summary', () => {
  it('counts nodes as the server does, every cloud subscription on one node', async () => {
    const role = (role: string, route: string) => ({ role, route, model_key: route.split('/')[1], thinking: false })
    const get = vi.fn(async (path: string) => {
      if (path === '/api/v1/health') return { status: 'ok', gateway: { state: 'ok' } }
      return {
        items: [{
          name: 'mixed', active: true, valid: true, error: null,
          roles: [role('a', 'edge/q'), role('b', 'gpu/q'), role('c', 'codex/g'), role('d', 'claude/s')],
        }],
      }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const system = app.runWithContext(() => useSystemStore())

    await system.loadSummary()

    expect(nodesOf(system.lineup).map((n) => n.node).sort()).toEqual(['cloud', 'gpu', 'edge'])
  })
})
