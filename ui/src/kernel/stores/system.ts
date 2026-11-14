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

  /**
   * The shell's readiness in one read (/readiness: health, lineups and sign-ins)
   * without spawning external CLI probes. Sign-ins too: a seat on one nobody
   * holds is setup still waiting on you.
   */
  function loadSummary(): Promise<void> {
    if (status.value === 'ready' || summaryStatus.value === 'ready') return Promise.resolve()
    if (loadPromise) return loadPromise
    if (summaryPromise) return summaryPromise
    summaryStatus.value = 'loading'
    summaryPromise = (async () => {
      try {
        const [shell, ms] = await timed(() => api.get('/api/v1/readiness'))
        health.value = toHealth(shell.health)
        if (!subscriptions.value.length) subscriptions.value = toProviders(shell.providers).subscriptions
        latencies.value = { ...latencies.value, health: ms }
        const items = Array.isArray(shell.lineups?.items) ? shell.lineups.items : []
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
              family: r.family ?? '',
              contextWindow: r.context_window ?? null,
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

  /** Health and sign-ins: the shell's readiness read (shared while in flight), or, to
   * ask the CLIs again, each on its own so the gateway's time is not the probe's. */
  async function healthAndSignIns(fresh: boolean) {
    if (!fresh) {
      const [r, ms] = await timed(() => api.get('/api/v1/readiness'))
      return { h: r.health, p: r.providers, hMs: ms, pMs: ms }
    }
    const [[h, hMs], [p, pMs]] = await Promise.all([
      timed(() => api.get('/api/v1/health')),
      timed(() => api.get('/api/v1/providers', { query: { fresh } })),
    ])
    return { h, p, hMs, pMs }
  }

  function read(fresh: boolean): Promise<void> {
    if (loadPromise) return loadPromise
    status.value = 'loading'
    error.value = null
    loadPromise = (async () => {
      try {
        const [{ h, p, hMs, pMs }, [m, mMs]] = await Promise.all([
          healthAndSignIns(fresh),
          timed(() => api.get('/api/v1/models')),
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
