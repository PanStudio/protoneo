import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import type { AppManifest } from '../api/types'
import { useKernelServices } from '../services'
import { mergeApps, type AppRunPage, type AppRunRef } from '../shell/registry'

export type LoadStatus = 'idle' | 'loading' | 'ready' | 'error'

export const useAppsStore = defineStore('apps', () => {
  const { api, apps: registry } = useKernelServices()

  const manifests = shallowRef<AppManifest[]>([])
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)

  const all = computed(() => mergeApps(manifests.value, registry))
  const nav = computed(() => all.value.filter((app) => app.served && app.to !== null))

  let pending: Promise<void> | null = null

  function load(): Promise<void> {
    if (pending) return pending
    status.value = 'loading'
    error.value = null
    pending = (async () => {
      try {
        const body = await api.get('/api/v1/apps')
        manifests.value = body.items
        status.value = 'ready'
      } catch (cause) {
        if (!(cause instanceof ApiError)) throw cause
        error.value = cause
        status.value = 'error'
      } finally {
        pending = null
      }
    })()
    return pending
  }

  /** The owning app's page for a run ("Open the review"), when the app is served and has one. */
  function runPage(run: AppRunRef & { app: string }): AppRunPage | null {
    return all.value.find((app) => app.name === run.app)?.runPage?.(run) ?? null
  }

  return { manifests, status, error, all, nav, load, runPage }
})
