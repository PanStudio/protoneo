import {
  createRouter,
  createWebHistory,
  type RouteRecordRaw,
  type Router,
  type RouterHistory,
} from 'vue-router'
import { TOKEN_PARAM } from './api/auth'
import { LEGACY_PREFIX } from './paths'
import type { AppRegistry } from './shell/registry'

export const UNAUTHORIZED_ROUTE = 'unauthorized'

export function createKernelRouter(apps: AppRegistry, history: RouterHistory = createWebHistory()): Router {
  const routes: RouteRecordRaw[] = [
    {
      path: '/',
      component: () => import('./shell/ShellLayout.vue'),
      children: [
        { path: '', name: 'home', component: () => import('./shell/HomePage.vue') },
        { path: 'runs', name: 'runs', component: () => import('./run/RunsPage.vue') },
        {
          path: 'runs/:runId',
          name: 'run',
          component: () => import('./run/RunPage.vue'),
          props: (route) => ({ runId: String(route.params.runId) }),
        },
        { path: 'settings', name: 'settings', component: () => import('./settings/SettingsPage.vue') },
        { path: 'sources', name: 'sources', component: () => import('./source/SourcesPage.vue') },
        {
          path: 'sources/:sourceId',
          name: 'source',
          component: () => import('./source/SourceViewer.vue'),
          props: (route) => ({
            sourceId: String(route.params.sourceId),
            focusSpanId: typeof route.query.span === 'string' ? route.query.span : null,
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
    {
      // The legacy UI is a separate Vue app; reaching it needs a full page load.
      path: `${LEGACY_PREFIX}/:rest(.*)*`,
      name: 'legacy',
      component: () => import('./shell/NotFoundPage.vue'),
      beforeEnter: (to) => {
        window.location.assign(to.fullPath)
        return false
      },
    },
  ]
  return createRouter({ history, routes })
}

/** Routes to the 401 page, remembering where the user was. Safe to call repeatedly. */
export async function routeToUnauthorized(router: Router): Promise<void> {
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
