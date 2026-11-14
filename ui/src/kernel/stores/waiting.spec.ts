import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ApiClient } from '../api/client'
import { ApiError } from '../api/problem'
import { kernelServicesKey } from '../services'
import DriveBar from '../shell/DriveBar.vue'
import type { AppRegistry, AppWaitingRead } from '../shell/registry'
import { useAppsStore } from './apps'
import { placeOf, useWaitingStore } from './waiting'

const Empty = defineComponent({ render: () => null })
const ui = (name: string) => ({ name, display_name: name, version: '1', description: '', ui: { route_prefix: `/${name}`, nav_label: name, icon: 'app' } })

describe('useWaitingStore', () => {
  it('lists app items, then runs awaiting a human that no listing app owns', async () => {
    const registry: AppRegistry = [
      {
        name: 'review',
        navLabel: 'Review',
        icon: 'document',
        routes: [{ path: '/review', component: Empty }],
        waiting: async () => async () => [{ id: 's1', title: 'A source', action: 'Pick the agenda', to: '/review/jobs/j1?tab=agenda' }],
      },
      { name: 'decision', navLabel: 'Decide', icon: 'scale', routes: [{ path: '/decision', component: Empty }] },
    ]
    const ui = (name: string, label: string) => ({ name, display_name: name, version: '1', description: '', ui: { route_prefix: `/${name}`, nav_label: label, icon: 'app' } })
    const runs = [
      { run_id: 'r1', app: 'review', title: 'Owned by review', status: 'awaiting_human' },
      { run_id: 'r2', app: 'decision', title: 'Which option', status: 'awaiting_human', created_at: '2026-01-02T00:00:00Z' },
    ]
    const get = vi.fn(async (path: string) => {
      if (path === '/api/v1/apps') return { items: [ui('review', 'Review'), ui('decision', 'Decide')] }
      return { waiting: { items: runs, next_cursor: null }, running: { items: [], next_cursor: null } }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: registry })
    app.use(createPinia())
    const [apps, waiting] = app.runWithContext(() => [useAppsStore(), useWaitingStore()] as const)

    await apps.load()
    await waiting.load(true)

    expect(waiting.status).toBe('ready')
    expect(waiting.items.map((i) => [i.from, i.title, i.action, i.to])).toEqual([
      ['Review', 'A source', 'Pick the agenda', '/review/jobs/j1?tab=agenda'],
      ['Runs', 'Which option', 'Answer the run', '/runs/r2'],
    ])
    expect(waiting.count).toBe(2)
  })

  it('waits for the app manifests before it counts, and shares one read', async () => {
    const registry: AppRegistry = [
      {
        name: 'review',
        navLabel: 'Review',
        icon: 'document',
        routes: [{ path: '/review', component: Empty }],
        waiting: async () => async () => [{ id: 's1', title: 'A source', action: 'Open your review', to: '/review/jobs/j1' }],
      },
    ]
    const get = vi.fn(async (path: string) => {
      if (path === '/api/v1/apps') {
        return { items: [{ name: 'review', display_name: 'review', version: '1', description: '', ui: { route_prefix: '/review', nav_label: 'Review', icon: 'app' } }] }
      }
      return { waiting: { items: [], next_cursor: null }, running: { items: [], next_cursor: null } }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: registry })
    app.use(createPinia())
    const waiting = app.runWithContext(() => useWaitingStore())

    await Promise.all([waiting.load(true), waiting.load(true)])

    expect(waiting.count).toBe(1)
    // Both run lists, waiting and running, come back in one read.
    expect(get.mock.calls.filter(([path]) => path.startsWith('/api/v1/runs'))).toHaveLength(1)
  })

  it('keeps what it last read when a list fails, and says the count is unread', async () => {
    let fail = false
    const registry: AppRegistry = [
      {
        name: 'review',
        navLabel: 'Review',
        icon: 'document',
        routes: [{ path: '/review', component: Empty }],
        waiting: async () => async () => {
          if (fail) throw new Error('down')
          return [{ id: 's1', title: 'A source', action: 'Open your review', to: '/review/jobs/j1' }]
        },
      },
    ]
    const get = vi.fn(async (path: string) => {
      if (path === '/api/v1/apps') {
        return { items: [{ name: 'review', display_name: 'review', version: '1', description: '', ui: { route_prefix: '/review', nav_label: 'Review', icon: 'app' } }] }
      }
      if (fail) throw new ApiError({ type: 'urn:protoneo:ui:network-error', title: 'The ProtoNeo server does not answer', status: 0 })
      return { waiting: { items: [], next_cursor: null }, running: { items: [], next_cursor: null } }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: registry })
    app.use(createPinia())
    const waiting = app.runWithContext(() => useWaitingStore())

    await waiting.load(true)
    expect([waiting.count, waiting.unread]).toEqual([1, false])
    fail = true
    await waiting.load(true)
    expect([waiting.count, waiting.unread]).toEqual([1, true])
  })

  it('reads what the apps do outside a run, and keeps it when a read fails', async () => {
    let fail = false
    const registry: AppRegistry = [
      {
        name: 'review',
        navLabel: 'Review',
        icon: 'document',
        routes: [{ path: '/review', component: Empty }],
        waiting: async () => async () => [],
        working: async () => {
          if (fail) throw new Error('down')
          return [{ id: 'report:s1', title: 'Writing the report on A source', to: '/review/jobs/j1' }]
        },
      },
    ]
    const get = vi.fn(async (path: string) => {
      if (path === '/api/v1/apps') {
        return { items: [{ name: 'review', display_name: 'review', version: '1', description: '', ui: { route_prefix: '/review', nav_label: 'Review', icon: 'app' } }] }
      }
      return { waiting: { items: [], next_cursor: null }, running: { items: [], next_cursor: null } }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: registry })
    app.use(createPinia())
    const waiting = app.runWithContext(() => useWaitingStore())

    await waiting.load(true)
    expect(waiting.working.map((w) => [w.from, w.title, w.to])).toEqual([['Review', 'Writing the report on A source', '/review/jobs/j1']])
    // Work is not a question for you: it never adds to what waits on you.
    expect(waiting.count).toBe(0)
    fail = true
    await waiting.load(true)
    expect(waiting.working.map((w) => w.id)).toEqual(['report:s1'])
    expect(waiting.unread).toBe(false)
  })

  it('reads the runs while the app lists are still out', async () => {
    let answer: (items: []) => void = () => {}
    const registry: AppRegistry = [
      {
        name: 'review',
        navLabel: 'Review',
        icon: 'document',
        routes: [{ path: '/review', component: Empty }],
        waiting: async () => () => new Promise((resolve) => (answer = resolve)),
      },
    ]
    const get = vi.fn(async (path: string) => {
      if (path === '/api/v1/apps') {
        return { items: [{ name: 'review', display_name: 'review', version: '1', description: '', ui: { route_prefix: '/review', nav_label: 'Review', icon: 'app' } }] }
      }
      return { waiting: { items: [], next_cursor: null }, running: { items: [], next_cursor: null } }
    })
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: registry })
    app.use(createPinia())
    const waiting = app.runWithContext(() => useWaitingStore())

    const loading = waiting.load(true)
    await vi.waitFor(() => expect(get.mock.calls.map(([path]) => path)).toContain('/api/v1/runs/live'))
    answer([])
    await loading
    expect(waiting.status).toBe('ready')
  })

  it('asks every list and the runs in one beat, once every app\'s code is in, and loads the code once', async () => {
    const asked: string[] = []
    const get = vi.fn(async (path: string) => {
      asked.push(path)
      if (path === '/api/v1/apps') return { items: [ui('review'), ui('write')] }
      return { waiting: { items: [], next_cursor: null }, running: { items: [], next_cursor: null } }
    })
    const loaded: Array<() => void> = []
    const code = (name: string) =>
      vi.fn(() => new Promise<AppWaitingRead>((resolve) => loaded.push(() => resolve(async () => {
        await get(`/api/v1/apps/${name}/waiting`)
        return []
      }))))
    const [review, write] = [code('review'), code('write')]
    const registry: AppRegistry = [
      { name: 'review', navLabel: 'Review', icon: 'document', routes: [{ path: '/review', component: Empty }], waiting: review },
      { name: 'write', navLabel: 'Write', icon: 'edit', routes: [{ path: '/write', component: Empty }], waiting: write },
    ]
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: registry })
    app.use(createPinia())
    const waiting = app.runWithContext(() => useWaitingStore())
    const beat = async () => {
      for (let i = 0; i < 20; i++) await Promise.resolve()
    }

    const first = waiting.load(true)
    // The code loads beside the manifests, before they answer.
    expect(loaded).toHaveLength(2)
    loaded[0]!()
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(asked).toEqual(['/api/v1/apps'])
    loaded[1]!()
    await beat()
    expect(asked.slice(1).sort()).toEqual(['/api/v1/apps/review/waiting', '/api/v1/apps/write/waiting', '/api/v1/runs/live'])
    await first

    asked.length = 0
    const again = waiting.load(true)
    await beat()
    expect(asked.sort()).toEqual(['/api/v1/apps/review/waiting', '/api/v1/apps/write/waiting', '/api/v1/runs/live'])
    await again
    expect([review.mock.calls.length, write.mock.calls.length]).toEqual([1, 1])
  })

  it('reads nothing more when the manifests say you are signed out', async () => {
    const get = vi.fn(async (_path: string) => {
      throw new ApiError({ type: 'urn:protoneo:auth:unauthorized', title: 'Sign in', status: 401 })
    })
    const registry: AppRegistry = [
      { name: 'review', navLabel: 'Review', icon: 'document', routes: [{ path: '/review', component: Empty }], waiting: async () => async () => [] },
    ]
    const app = createApp(Empty)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: registry })
    app.use(createPinia())
    const waiting = app.runWithContext(() => useWaitingStore())

    await waiting.load(true)

    expect(get.mock.calls.map(([path]) => path)).toEqual(['/api/v1/apps'])
    expect([waiting.status, waiting.unread]).toEqual(['ready', true])
  })

  it('the drive bar, mounted once the boot read is in, does not read again', async () => {
    const get = vi.fn(async (path: string) => {
      if (path === '/api/v1/apps') return { items: [] }
      return { waiting: { items: [], next_cursor: null }, running: { items: [], next_cursor: null } }
    })
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: Empty }] })
    const app = createApp(DriveBar)
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia()).use(router)
    await router.push('/')
    await app.runWithContext(() => useWaitingStore().load())
    const asked = get.mock.calls.length

    app.mount(document.createElement('div'))
    await new Promise((resolve) => setTimeout(resolve, 10))

    expect(get.mock.calls.length).toBe(asked)
    app.unmount()
  })

  it('names the place an item waits, so a count that mixes apps reads plainly', () => {
    const base = { id: 'w', title: 'paper.md', action: 'Ask again', to: '/write/w' }
    expect(placeOf({ ...base, from: 'Write' })).toBe('Write')
    expect(placeOf({ ...base, from: 'Runs', where: 'decision' })).toBe('Runs · decision')
  })
})
