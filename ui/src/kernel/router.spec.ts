import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h } from 'vue'
import { createMemoryHistory } from 'vue-router'
import { createApiClient } from './api/client'
import { createKernelRouter, routeToUnauthorized, UNAUTHORIZED_ROUTE } from './router'
import { kernelServicesKey } from './services'

describe('kernel router', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('sends a 401 to the unauthorized page without echoing the token', async () => {
    const router = createKernelRouter([], createMemoryHistory())
    await router.push('/some/page?token=bad&tab=2')

    await routeToUnauthorized(router)

    expect(router.currentRoute.value.name).toBe(UNAUTHORIZED_ROUTE)
    expect(router.currentRoute.value.query.from).toBe('/some/page?tab=2')

    // A second 401 while on the page keeps the original destination.
    await routeToUnauthorized(router)
    expect(router.currentRoute.value.query.from).toBe('/some/page?tab=2')
  })

  it('routes a 401 from before the first navigation once it lands', async () => {
    const router = createKernelRouter([], createMemoryHistory())
    const refused = routeToUnauthorized(router)
    await router.push('/some/page?tab=2')
    await refused

    expect(router.currentRoute.value.name).toBe(UNAUTHORIZED_ROUTE)
    expect(router.currentRoute.value.query.from).toBe('/some/page?tab=2')
  })

  it('resolves /setup and /settings/:section routes', () => {
    const router = createKernelRouter([], createMemoryHistory())
    expect(router.resolve('/setup').name).toBe('setup')
    expect(router.resolve('/settings').name).toBe('settings')
    expect(router.resolve('/settings/appearance').params.section).toBe('appearance')
  })

  it('redirects first visit to /setup only when nothing is configured', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const fetcher = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      const health = { status: 'degraded', version: '0.3.0', gateway: { state: 'unreachable', detail: 'no gateway' } }
      if (url.endsWith('/api/v1/health')) {
        return new Response(JSON.stringify(health), { status: 200, headers: { 'content-type': 'application/json' } })
      }
      if (url.endsWith('/api/v1/readiness')) {
        return new Response(
          JSON.stringify({ health, lineups: { items: [] }, providers: { endpoints: [], subscriptions: [] } }),
          { status: 200, headers: { 'content-type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/models')) {
        return new Response(JSON.stringify({ catalog: [], lineup: null, subscription_models: [] }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      }
      return new Response(JSON.stringify({ endpoints: [], subscriptions: [] }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    })
    const api = createApiClient({
      baseUrl: 'http://localhost:5002',
      fetch: fetcher,
      auth: { bearer: () => 'tok', confirmed: () => undefined },
    })
    const router = createKernelRouter([], createMemoryHistory())
    const host = document.createElement('div')
    const app = createApp({ render: () => h('div') })
    app.provide(kernelServicesKey, { api, apps: [] }).use(pinia).use(router).mount(host)

    await router.push('/')
    expect(router.currentRoute.value.name).toBe('setup')

    // Subsequent visit to / stays on home once setup has been visited.
    await router.push('/')
    expect(router.currentRoute.value.name).toBe('home')
    app.unmount()
  })
})
