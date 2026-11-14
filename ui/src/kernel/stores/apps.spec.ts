import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../api/client'
import { ApiError } from '../api/problem'
import type { AppManifest } from '../api/types'
import { kernelServicesKey } from '../services'
import { mergeApps, type AppRegistry } from '../shell/registry'
import { useAppsStore } from './apps'

const Empty = defineComponent({ render: () => null })

const registry: AppRegistry = [
  { name: 'review', navLabel: 'Review', icon: 'document', routes: [{ path: '/review', component: Empty }] },
  { name: 'decision', navLabel: 'Decision', icon: 'scale', routes: [{ path: '/decision', component: Empty }] },
]

const manifest = (name: string, ui: AppManifest['ui']): AppManifest => ({
  name,
  display_name: name.toUpperCase(),
  version: '0.3.0',
  description: `${name} app`,
  ui,
})

describe('mergeApps', () => {
  it('joins server manifests with the static registry', () => {
    const merged = mergeApps(
      [
        manifest('review', { route_prefix: '/review', nav_label: 'Reviews', icon: 'history' }),
        manifest('headless', null),
        manifest('server_only', { route_prefix: '/server-only', nav_label: 'Server only', icon: 'nope' }),
      ],
      registry,
    )

    expect(merged).toEqual([
      // Server label and icon win; the route comes from the build.
      { name: 'review', label: 'Reviews', icon: 'history', description: 'review app', version: '0.3.0', to: '/review', served: true, links: [], home: null, sourceNoun: null, waiting: null, working: null, runPage: null },
      // No UI plugin: listed, not navigable.
      { name: 'headless', label: 'HEADLESS', icon: 'app', description: 'headless app', version: '0.3.0', to: null, served: false, links: [], home: null, sourceNoun: null, waiting: null, working: null, runPage: null },
      // Served with a UI plugin, but this build ships no routes for it.
      { name: 'server_only', label: 'Server only', icon: 'nope', description: 'server_only app', version: '0.3.0', to: null, served: true, links: [], home: null, sourceNoun: null, waiting: null, working: null, runPage: null },
      // In the build but not on the server.
      { name: 'decision', label: 'Decision', icon: 'scale', description: '', version: null, to: null, served: false, links: [], home: null, sourceNoun: null, waiting: null, working: null, runPage: null },
    ])
  })
})

function setup(get: (path: string) => Promise<unknown>, apps: AppRegistry = registry) {
  const api = { get: vi.fn(get) } as unknown as ApiClient
  const app = createApp(Empty)
  app.provide(kernelServicesKey, { api, apps })
  app.use(createPinia())
  return { api, store: app.runWithContext(() => useAppsStore()) }
}

describe('useAppsStore', () => {
  it('loads manifests and exposes only navigable apps in nav', async () => {
    const { api, store } = setup(async () => ({
      items: [manifest('review', { route_prefix: '/review', nav_label: 'Review', icon: 'document' }), manifest('decision', null)],
    }))

    expect(store.status).toBe('idle')
    const pending = store.load()
    expect(store.status).toBe('loading')
    await pending

    expect(api.get).toHaveBeenCalledWith('/api/v1/apps')
    expect(store.status).toBe('ready')
    expect(store.all.map((a) => a.name)).toEqual(['review', 'decision'])
    expect(store.nav.map((a) => a.name)).toEqual(['review'])
  })

  it('records API errors instead of throwing', async () => {
    const error = new ApiError({ type: 'urn:x:auth', title: 'Unauthorized', status: 401 })
    const { store } = setup(async () => {
      throw error
    })

    await store.load()

    expect(store.status).toBe('error')
    expect(store.error).toBe(error)
    expect(store.nav).toEqual([])
    // Registry-only entries still show on the start page, marked as not served.
    expect(store.all.every((a) => !a.served)).toBe(true)
  })

  it("links a run to its served app's own page, and nowhere else", async () => {
    const page = (run: { id: string; meta: Readonly<Record<string, unknown>> }) =>
      typeof run.meta.job === 'string' ? { to: `/x/${run.meta.job}`, label: 'Open it' } : null
    const withPages: AppRegistry = registry.map((entry) => ({ ...entry, runPage: page }))
    const { store } = setup(
      async () => ({ items: [manifest('review', { route_prefix: '/review', nav_label: 'Review', icon: 'document' }), manifest('decision', null)] }),
      withPages,
    )
    await store.load()

    expect(store.runPage({ app: 'review', id: 'r1', meta: { job: 'j1' } })).toEqual({ to: '/x/j1', label: 'Open it' })
    expect(store.runPage({ app: 'review', id: 'r1', meta: {} })).toBeNull()
    // Not served, or not registered: the run page shows no link.
    expect(store.runPage({ app: 'decision', id: 'r2', meta: { job: 'j2' } })).toBeNull()
    expect(store.runPage({ app: 'ghost', id: 'r3', meta: { job: 'j3' } })).toBeNull()
  })
})
