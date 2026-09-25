// System state for readiness and settings views: health (with the gateway
// state), the model catalog with the active lineup, and providers.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import {
  toHealth,
  toModels,
  toProviders,
  type CatalogModel,
  type Endpoint,
  type Lineup,
  type Subscription,
  type SystemHealth,
} from '../settings/adapters'
import type { LoadStatus } from './apps'

export const useSystemStore = defineStore('system', () => {
  const { api } = useKernelServices()

  const health = shallowRef<SystemHealth | null>(null)
  const lineup = shallowRef<Lineup | null>(null)
  const catalog = shallowRef<CatalogModel[]>([])
  const endpoints = shallowRef<Endpoint[]>([])
  const subscriptions = shallowRef<Subscription[]>([])
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const discovering = ref(false)

  async function load(): Promise<void> {
    status.value = 'loading'
    error.value = null
    try {
      const [h, m, p] = await Promise.all([
        api.get('/api/v1/health'),
        api.get('/api/v1/models'),
        api.get('/api/v1/providers'),
      ])
      health.value = toHealth(h)
      const models = toModels(m)
      lineup.value = models.lineup
      catalog.value = models.catalog
      const providers = toProviders(p)
      endpoints.value = providers.endpoints
      subscriptions.value = providers.subscriptions
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
  }

  async function discover(): Promise<void> {
    discovering.value = true
    try {
      await api.post('/api/v1/models/discover')
      await load()
    } finally {
      discovering.value = false
    }
  }

  return { health, lineup, catalog, endpoints, subscriptions, status, error, discovering, load, discover }
})
