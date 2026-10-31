// One ensemble: its result and the runs behind it, refreshed while any panel
// is still deliberating.
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { TERMINAL_RUN_STATUSES, toRunInfo, type Criterion, type RunInfo } from '../run/adapters'
import { useKernelServices } from '../services'
import type { LoadStatus } from '../stores/apps'
import { toEnsemble, type Ensemble } from './model'

const POLL_MS = 3000

function ensembleStoreSetup(ensembleId: string) {
  const { api } = useKernelServices()
  const ensemble = shallowRef<Ensemble | null>(null)
  const runs = shallowRef<Record<string, RunInfo>>({})
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  let timer: ReturnType<typeof setTimeout> | null = null
  let viewers = 0

  const criteria = computed<Criterion[]>(() => {
    const first = ensemble.value?.runIds.map((id) => runs.value[id]).find((r) => r && r.criteria.length)
    return first?.criteria ?? []
  })
  const settled = computed(
    () =>
      !!ensemble.value &&
      ensemble.value.status !== 'running' &&
      ensemble.value.status !== 'created' &&
      ensemble.value.runIds.every((id) => TERMINAL_RUN_STATUSES.has(runs.value[id]?.status ?? '')),
  )

  async function fetchRuns(ids: readonly string[]): Promise<void> {
    const pending = ids.filter((id) => !TERMINAL_RUN_STATUSES.has(runs.value[id]?.status ?? ''))
    const fetched = await Promise.all(pending.map(async (id) => toRunInfo(await api.get('/api/v1/runs/{id}', { path: { id } }))))
    runs.value = { ...runs.value, ...Object.fromEntries(fetched.map((r) => [r.runId, r])) }
  }

  async function load(): Promise<void> {
    if (!ensemble.value) status.value = 'loading'
    error.value = null
    try {
      const next = toEnsemble(await api.get('/api/v1/ensembles/{ensemble_id}', { path: { ensemble_id: ensembleId } }))
      await fetchRuns(next.runIds)
      ensemble.value = next
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
    schedule()
  }

  function schedule(): void {
    if (timer) clearTimeout(timer)
    timer = null
    if (viewers > 0 && status.value === 'ready' && !settled.value) timer = setTimeout(() => void load(), POLL_MS)
  }

  function attach(): void {
    viewers += 1
    void load()
  }

  function detach(): void {
    viewers = Math.max(0, viewers - 1)
    if (viewers === 0 && timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  return { ensembleId, ensemble, runs, status, error, criteria, settled, load, attach, detach }
}

export function useEnsembleStore(ensembleId: string) {
  return defineStore(`ensemble:${ensembleId}`, () => ensembleStoreSetup(ensembleId))()
}
