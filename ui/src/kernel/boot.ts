// Builds and mounts the kernel app with its services, store and router.
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { createTokenBootstrap } from './api/auth'
import { createApiClient } from './api/client'
import { createKernelRouter, routeToUnauthorized } from './router'
import { kernelServicesKey } from './services'
import type { AppRegistry } from './shell/registry'
import { useAppsStore } from './stores/apps'

export function mountKernel(selector: string, apps: AppRegistry): void {
  const router = createKernelRouter(apps)
  const api = createApiClient({
    auth: createTokenBootstrap(window),
    onUnauthorized: () => void routeToUnauthorized(router),
  })
  const app = createApp(App)
    .provide(kernelServicesKey, { api, apps })
    .use(createPinia())
    .use(router)
  // The served apps are the root of the nav, Home and the drive bar; their
  // read starts now, beside the first route's code, not after it.
  void app.runWithContext(() => useAppsStore().load())
  app.mount(selector)
}
