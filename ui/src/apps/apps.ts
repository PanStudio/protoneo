// Static registry of app UIs, compiled into the build. The kernel shell merges
// it with the manifests the server returns from GET /api/v1/apps; an app shows
// in navigation only when the server serves it. Route components are lazy.
import type { AppRegistry } from '../kernel/shell/registry'

export const apps: AppRegistry = [
  {
    name: 'review',
    navLabel: 'Review',
    icon: 'document',
    routes: [
      {
        path: '/review',
        name: 'review-home',
        component: () => import('./review/ReviewHome.vue'),
      },
      { path: '/review/new', name: 'review-new', component: () => import('./review/LaunchView.vue') },
      {
        path: '/review/jobs/:jobId',
        name: 'review-job',
        component: () => import('./review/JobPage.vue'),
        props: (route) => ({ jobId: String(route.params.jobId) }),
      },
    ],
  },
]
