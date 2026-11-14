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
import { readChecks, saveChecks, toChecks, type LiveCheck } from './checks'

// Subscription routes the server places on its one "cloud" node.
const CLOUD = /^(codex|claude|copilot)\//

export const useSystemStore = defineStore('system', () => {
  const { api } = useKernelServices()

  const health = shallowRef<SystemHealth | null>(null)
  const lineup = shallowRef<Lineup | null>(null)
  const catalog = shallowRef<CatalogModel[]>([])
  const endpoints = shallowRef<Endpoint[]>([])
  const subscriptions = shallowRef<Subscription[]>([])
  const status = ref<LoadStatus>('idle')
  const summaryStatus = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const discovering = ref(false)
  const checkedAt = ref<string | null>(null)
  /** Each endpoint's (or provider's) last live probe, kept across reloads; /providers never clears it. */
  const liveChecks = shallowRef<Record<string, LiveCheck>>(readChecks())
  const latencies = shallowRef<{ health: number | null; models: number | null; providers: number | null }>({
    health: null,
    models: null,
    providers: null,
  })
  let loadPromise: Promise<void> | null = null
  let summaryPromise: Promise<void> | null = null

  async function timed<T>(fn: () => Promise<T>): Promise<[T, number]> {
    const start = performance.now()
    const out = await fn()
    return [out, Math.max(1, Math.round(performance.now() - start))]
  }

  /** Fast shell readiness read (/health + /lineups) without spawning external CLI probes. */
  function loadSummary(): Promise<void> {
    if (status.value === 'ready' || summaryStatus.value === 'ready') return Promise.resolve()
    if (loadPromise) return loadPromise
    if (summaryPromise) return summaryPromise
    summaryStatus.value = 'loading'
    summaryPromise = (async () => {
      try {
        // Sign-ins too: a seat on one nobody holds is setup still waiting on you.
        const [[h, hMs], ls, p] = await Promise.all([
          timed(() => api.get('/api/v1/health')),
          api.get('/api/v1/lineups').catch(() => ({ items: [] })),
          api.get('/api/v1/providers').catch(() => null),
        ])
        health.value = toHealth(h)
        if (p && !subscriptions.value.length) subscriptions.value = toProviders(p).subscriptions
        latencies.value = { ...latencies.value, health: hMs }
        const items = Array.isArray((ls as { items?: unknown }).items) ? ls.items : []
        const active = items.find((item) => item.active && item.valid)
        if (active && !lineup.value) {
          lineup.value = {
            name: active.name,
            roles: (active.roles ?? []).map((r) => ({
              role: r.role,
              modelKey: r.model_key,
              route: r.route,
              // As the server counts them: every cloud subscription is one node.
              node: CLOUD.test(r.route) ? 'cloud' : r.route.split('/')[0] || 'unknown',
              family: '',
              contextWindow: null,
              thinking: r.thinking === true,
              locality: CLOUD.test(r.route) ? 'cloud' : 'lan',
            })),
          }
        }
        summaryStatus.value = 'ready'
      } catch (cause) {
        if (!(cause instanceof ApiError)) throw cause
        error.value = cause
        summaryStatus.value = 'error'
      } finally {
        summaryPromise = null
      }
    })()
    return summaryPromise
  }

  /** Health, the model catalog and providers; sign-ins are the server's last answer. */
  function load(): Promise<void> {
    return read(false)
  }

  /** As load(), but the server asks the Claude and Copilot CLIs again: for Check again and after a sign-in change. */
  function recheck(): Promise<void> {
    return read(true)
  }

  function read(fresh: boolean): Promise<void> {
    if (loadPromise) return loadPromise
    status.value = 'loading'
    error.value = null
    loadPromise = (async () => {
      try {
        const [[h, hMs], [m, mMs], [p, pMs]] = await Promise.all([
          timed(() => api.get('/api/v1/health')),
          timed(() => api.get('/api/v1/models')),
          timed(() => api.get('/api/v1/providers', { query: { fresh } })),
        ])
        health.value = toHealth(h)
        const models = toModels(m)
        lineup.value = models.lineup
        catalog.value = models.catalog
        const providers = toProviders(p)
        endpoints.value = providers.endpoints
        subscriptions.value = providers.subscriptions
        latencies.value = { health: hMs, models: mMs, providers: pMs }
        checkedAt.value = new Date().toISOString()
        summaryStatus.value = 'ready'
        status.value = 'ready'
      } catch (cause) {
        if (!(cause instanceof ApiError)) throw cause
        error.value = cause
        status.value = 'error'
      } finally {
        loadPromise = null
      }
    })()
    return loadPromise
  }

  async function discover(): Promise<void> {
    discovering.value = true
    try {
      const body = await api.post('/api/v1/models/discover')
      liveChecks.value = { ...liveChecks.value, ...toChecks(body, new Date().toISOString()) }
      saveChecks(liveChecks.value)
      await load()
    } finally {
      discovering.value = false
    }
  }

  /** The last live check of one endpoint or provider, or null if it was never probed. */
  function liveCheck(id: string): LiveCheck | null {
    return liveChecks.value[id] ?? null
  }

  return {
    health, lineup, catalog, endpoints, subscriptions, status, summaryStatus,
    error, discovering, checkedAt, latencies, liveChecks, liveCheck, load, recheck, loadSummary,
    discover,
  }
})
