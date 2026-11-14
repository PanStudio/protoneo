import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ApiClient } from '../api/client'
import { ApiError } from '../api/problem'
import { kernelServicesKey } from '../services'
import RunConsole from './RunConsole.vue'

const store = vi.hoisted(() => ({ value: null as unknown }))
vi.mock('../stores/run', () => ({ useRunStore: () => store.value }))

let app: App | null = null
afterEach(() => app?.unmount())

async function mount(status: number): Promise<HTMLElement> {
  store.value = {
    status: 'error', run: null, runStatus: null, isTerminal: false, landed: false,
    error: new ApiError({ type: 'about:blank', title: 'Not found', status, detail: "run 'run_x' not found" }),
    participants: [], ledger: [], steps: [], awaitingHuman: [], feed: { humanTasks: {} },
    attach: () => undefined, detach: () => undefined, load: vi.fn(),
  }
  const blank = { render: () => null }
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/runs', name: 'runs', component: blank }, { path: '/runs/:id', component: blank }] })
  await router.push('/runs/run_x')
  const host = document.createElement('div')
  app = createApp({ render: () => h(RunConsole, { runId: 'run_x' }) }).use(router).use(createPinia())
  app.provide(kernelServicesKey, { api: {} as ApiClient, apps: [] })
  app.mount(host)
  return host
}

describe('RunConsole', () => {
  it('reads a run the server does not have as gone, with no retry that cannot help', async () => {
    const host = await mount(404)
    expect(host.textContent).toContain('This run is not here')
    expect(host.querySelector('a')?.textContent?.trim()).toBe('All runs')
    expect([...host.querySelectorAll('button')].map((b) => b.textContent?.trim())).not.toContain('Try again')
  })

  it('keeps the retry for a run that failed to load', async () => {
    const host = await mount(503)
    expect(host.textContent).toContain('Could not load this run')
    expect(host.textContent).not.toContain('is not here')
  })
})
