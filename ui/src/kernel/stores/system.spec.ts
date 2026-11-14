import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import { createApiClient, type ApiClient } from '../api/client'
import { kernelServicesKey } from '../services'
import { nodesOf } from '../settings/adapters'
import { useSettingsStore } from './settings'
import { useSystemStore } from './system'

const Empty = defineComponent({ render: () => null })

describe('useSystemStore summary', () => {
  it('counts nodes as the server does, every cloud subscription on one node', async () => {
    const role = (role: string, route: string) => ({ role, route, model_key: route.split('/')[1], thinking: false })
    const get = vi.fn(async (path: string) => {
      if (path !== '/api/v1/readiness') throw new Error(`unexpected read ${path}`)
      return {
        health: { status: 'ok', version: '0.3.0', gateway: { state: 'ok' } },
        lineups: {
          items: [{
            name: 'mixed', active: true, valid: true, error: null,
            roles: [role('a', 'edge/q'), role('b', 'gpu/q'), role('c', 'codex/g'), role('d', 'claude/s')],
          }],
        },
        providers: { endpoints: [], subscriptions: [{ provider: 'claude_code', logged_in: true }] },
      }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const system = app.runWithContext(() => useSystemStore())

    await system.loadSummary()

    expect(get).toHaveBeenCalledTimes(1)
    expect(nodesOf(system.lineup).map((n) => n.node).sort()).toEqual(['cloud', 'gpu', 'edge'])
    expect(system.health?.gateway.state).toBe('ok')
    expect(system.subscriptions.map((s) => s.loggedIn)).toEqual([true])
  })
})

describe('useSystemStore sign-ins', () => {
  it('takes the server’s last answer on load and asks the CLIs again only on recheck', async () => {
    const health = { status: 'ok', gateway: { state: 'ok' } }
    const providers = { endpoints: [], subscriptions: [] }
    const get = vi.fn(async (path: string, _opts?: unknown) => {
      if (path === '/api/v1/readiness') return { health, lineups: { items: [] }, providers }
      if (path === '/api/v1/health') return health
      if (path === '/api/v1/models') return { models: [], lineup: null }
      return providers
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia())
    const system = app.runWithContext(() => useSystemStore())
    const asked = () => get.mock.calls.filter(([path]) => path === '/api/v1/providers').map(([, opts]) => opts)

    await system.load()
    await system.recheck()

    // The last answer comes with readiness; only the recheck asks /providers.
    expect(asked()).toEqual([{ query: { fresh: true } }])
    expect(get.mock.calls.filter(([path]) => path === '/api/v1/readiness')).toHaveLength(1)
  })
})

describe('the settings page reads', () => {
  it('shares one readiness read between the shell, the system and the settings stores', async () => {
    const bodies: Record<string, unknown> = {
      '/api/v1/readiness': { health: { status: 'ok', gateway: { state: 'ok' } }, lineups: { items: [] }, providers: { endpoints: [], subscriptions: [] } },
      '/api/v1/models': { models: [], lineup: null },
      '/api/v1/settings': {},
    }
    const fetch = vi.fn(async (url: RequestInfo | URL) => {
      const path = new URL(String(url), 'http://x').pathname
      return new Response(JSON.stringify(bodies[path] ?? {}), { headers: { 'content-type': 'application/json' } })
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: createApiClient({ fetch }), apps: [] })
    app.use(createPinia())
    const [system, settings] = app.runWithContext(() => [useSystemStore(), useSettingsStore()] as const)

    await Promise.all([system.loadSummary(), system.load(), settings.load()])

    const paths = fetch.mock.calls.map(([url]) => new URL(String(url), 'http://x').pathname).sort()
    expect(paths).toEqual(['/api/v1/models', '/api/v1/readiness', '/api/v1/settings'])
  })
})
