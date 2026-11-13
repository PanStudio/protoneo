import { getActivePinia } from 'pinia'
import {
  createRouter,
  createWebHistory,
  type RouteRecordRaw,
  type Router,
  type RouterHistory,
} from 'vue-router'
import { TOKEN_PARAM } from './api/auth'
import type { AppRegistry } from './shell/registry'
import { withViewTransition } from './shell/viewTransition'

export const UNAUTHORIZED_ROUTE = 'unauthorized'
const SETUP_VISITED_KEY = 'protoneo.setup.visited'

function setupAlreadyVisited(): boolean {
  try {
    return typeof window !== 'undefined' && window.localStorage?.getItem(SETUP_VISITED_KEY) === '1'
  } catch {
    return false
  }
}

export function createKernelRouter(apps: AppRegistry, history: RouterHistory = createWebHistory()): Router {
  const routes: RouteRecordRaw[] = [
    {
      path: '/',
      component: () => import('./shell/ShellLayout.vue'),
      children: [
        { path: '', name: 'home', component: () => import('./shell/HomePage.vue') },
        { path: 'setup', name: 'setup', component: () => import('./setup/SetupPage.vue') },
        { path: 'runs', name: 'runs', component: () => import('./run/RunsPage.vue') },
        {
          path: 'runs/:runId',
          name: 'run',
          component: () => import('./run/RunPage.vue'),
          props: (route) => ({ runId: String(route.params.runId) }),
        },
        {
          path: 'ensembles/:ensembleId',
          name: 'ensemble',
          component: () => import('./ensemble/EnsemblePage.vue'),
          props: (route) => ({ ensembleId: String(route.params.ensembleId) }),
        },
        { path: 'design', name: 'design', component: () => import('./shell/DesignPage.vue') },
        { path: 'settings/:section?', name: 'settings', component: () => import('./settings/SettingsPage.vue') },
        { path: 'sources', name: 'sources', component: () => import('./source/SourcesPage.vue') },
        {
          path: 'sources/:sourceId',
          name: 'source',
          component: () => import('./source/SourcePage.vue'),
          props: (route) => ({
            sourceId: String(route.params.sourceId),
            focusSpanId: typeof route.query.span === 'string' ? route.query.span : null,
            focusQuote: typeof route.query.quote === 'string' ? route.query.quote : null,
            runId: typeof route.query.run === 'string' ? route.query.run : null,
          }),
        },
        ...apps.flatMap((app) => app.routes),
        { path: ':unmatched(.*)*', name: 'not-found', component: () => import('./shell/NotFoundPage.vue') },
      ],
    },
    {
      path: '/unauthorized',
      name: UNAUTHORIZED_ROUTE,
      component: () => import('./shell/UnauthorizedPage.vue'),
    },
  ]
  const router = createRouter({ history, routes })

  // Redirect to /setup on first visit only when readiness shows nothing is configured.
  router.beforeEach(async (to) => {
    if (to.name !== 'home' || setupAlreadyVisited() || !getActivePinia()) return undefined
    try {
      const [{ hasVisitedSetup, isNothingConfigured, markSetupVisited }, { useSystemStore }] = await Promise.all([
        import('./setup/setup'),
        import('./stores/system'),
      ])
      if (hasVisitedSetup()) return undefined
      const system = useSystemStore()
      await system.loadSummary()
      if (system.health?.gateway.state === 'ok' || system.lineup !== null) return undefined
      if (system.status === 'idle') await system.load()
      if (
        system.status === 'ready' &&
        isNothingConfigured({
          health: system.health,
          lineup: system.lineup,
          subscriptions: system.subscriptions,
          catalogCount: system.catalog.length,
        })
      ) {
        markSetupVisited()
        return { name: 'setup' }
      }
    } catch {
      // Bare router in tests without provided kernel services stays on the requested route.
    }
    return undefined
  })

  let firstNav = true
  router.beforeResolve((to, from) => {
    if (firstNav) {
      firstNav = false
      return
    }
    if (to.path === from.path && to.query.tab === from.query.tab) return
    withViewTransition(() => undefined)
  })

  return router
}

/** Routes to the 401 page, remembering where the user was. Safe to call repeatedly. */
export async function routeToUnauthorized(router: Router): Promise<void> {
  // A read started at boot can be refused before the first navigation lands;
  // wait for it, so the page still knows where to send you back.
  if (router.currentRoute.value.matched.length === 0) await router.isReady().catch(() => undefined)
  const current = router.currentRoute.value
  if (current.name === UNAUTHORIZED_ROUTE) return
  let from: string | undefined
  if (current.matched.length > 0) {
    // A rejected token must not be echoed into the address bar or history.
    const { [TOKEN_PARAM]: _token, ...query } = current.query
    from = router.resolve({ path: current.path, query, hash: current.hash }).fullPath
  }
  await router.replace({ name: UNAUTHORIZED_ROUTE, query: from ? { from } : {} })
}
