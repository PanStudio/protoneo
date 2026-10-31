// Decision programs, this app's runs (the kernel run list filtered by app)
// and the launch call.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import { toPage, toRunInfo, type RunInfo } from '../../kernel/run/adapters'
import { useKernelServices } from '../../kernel/services'
import type { LoadStatus } from '../../kernel/stores/apps'
import { toLaunchOptions, toProgram, type DecisionProgram, type OptionDraft } from './api'

export interface LaunchRequest {
  programId: string
  sourceId: string
  options: OptionDraft[]
  title: string
  seed: number
}

export const useDecisionStore = defineStore('decision', () => {
  const { api } = useKernelServices()
  const programs = shallowRef<DecisionProgram[]>([])
  const runs = shallowRef<RunInfo[]>([])
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)

  async function load(): Promise<void> {
    status.value = 'loading'
    error.value = null
    try {
      const [p, r] = await Promise.all([
        api.get('/api/v1/apps/decision/programs'),
        api.get('/api/v1/runs', { query: { app: 'decision', limit: 50 } }),
      ])
      programs.value = (Array.isArray(p) ? p : []).map(toProgram)
      runs.value = toPage(r, toRunInfo).items
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
  }

  /** Creates and starts the run; returns its id. */
  async function launch(req: LaunchRequest): Promise<string> {
    const body = await api.post('/api/v1/apps/decision/runs', {
      body: {
        program_id: req.programId,
        source_id: req.sourceId,
        options: toLaunchOptions(req.options),
        seed: req.seed,
        ...(req.title.trim() ? { title: req.title.trim() } : {}),
      },
    })
    return String((body as Record<string, unknown>).run_id ?? '')
  }

  return { programs, runs, status, error, load, launch }
})
