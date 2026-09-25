import { describe, expect, it } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import { createKernelRouter, routeToUnauthorized, UNAUTHORIZED_ROUTE } from './router'
import { isLegacyPath } from './paths'

describe('kernel router', () => {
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

  it('recognizes legacy paths', () => {
    expect(isLegacyPath('/legacy')).toBe(true)
    expect(isLegacyPath('/legacy/session/abc')).toBe(true)
    expect(isLegacyPath('/legacyish')).toBe(false)
    expect(isLegacyPath('/')).toBe(false)
  })
})
