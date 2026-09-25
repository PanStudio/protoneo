// Builds and mounts the kernel app. Loaded lazily by main.ts so that neither
// kernel code nor kernel global styles reach the legacy UI.
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { createTokenBootstrap } from './api/auth'
import { createApiClient } from './api/client'
import { createKernelRouter, routeToUnauthorized } from './router'
import { kernelServicesKey } from './services'
import type { AppRegistry } from './shell/registry'

export function mountKernel(selector: string, apps: AppRegistry): void {
  const router = createKernelRouter(apps)
  const api = createApiClient({
    auth: createTokenBootstrap(window),
    onUnauthorized: () => void routeToUnauthorized(router),
  })
  createApp(App)
    .provide(kernelServicesKey, { api, apps })
    .use(createPinia())
    .use(router)
    .mount(selector)
}
