// Decision programs, this app's runs (the kernel run list filtered by app),
// the option you chose for each run (saved on the server) and the launch call.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import { toPage, toRunInfo, type RunInfo } from '../../kernel/run/adapters'
import { useKernelServices } from '../../kernel/services'
import type { LoadStatus } from '../../kernel/stores/apps'
import { draftFromRun, toLaunchOptions, toProgram, type DecisionProgram, type LaunchDraft, type OptionDraft } from './api'

export interface LaunchRequest {
  programId: string
  sourceId: string
  options: OptionDraft[]
  title: string
  seed: number
}

/** The option you chose for a run, and when. */
export interface Choice {
  option: string
  at: string
}

export const useDecisionStore = defineStore('decision', () => {
  const { api } = useKernelServices()
  const programs = shallowRef<DecisionProgram[]>([])
  const runs = shallowRef<RunInfo[]>([])
  const choices = shallowRef<Readonly<Record<string, Choice>>>({})
  const choosing = ref<string | null>(null)
  const choiceError = shallowRef<ApiError | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)

  function keep(rows: readonly { run_id: string; option_id?: string | null; chosen_at?: string | null }[]): void {
    const next: Record<string, Choice> = {}
    for (const c of rows) if (c.option_id) next[c.run_id] = { option: c.option_id, at: c.chosen_at ?? '' }
    choices.value = next
  }

  function choiceOf(runId: string): Choice | null {
    return choices.value[runId] ?? null
  }

  async function loadChoices(): Promise<void> {
    try {
      keep(await api.get('/api/v1/apps/decision/choices'))
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      choiceError.value = cause
    }
  }

  /** Records the option you chose for a run; `null` takes it back. */
  async function choose(runId: string, option: string | null): Promise<void> {
    choosing.value = runId
    choiceError.value = null
    try {
      const saved = await api.put('/api/v1/apps/decision/runs/{run_id}/choice', { path: { run_id: runId }, body: { option_id: option } })
      const next = { ...choices.value }
      if (saved.option_id) next[runId] = { option: saved.option_id, at: saved.chosen_at ?? '' }
      else delete next[runId]
      choices.value = next
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      choiceError.value = cause
    } finally {
      choosing.value = null
    }
  }

  async function load(): Promise<void> {
    status.value = 'loading'
    error.value = null
    try {
      const [p, r, c] = await Promise.all([
        api.get('/api/v1/apps/decision/programs'),
        api.get('/api/v1/runs', { query: { app: 'decision', limit: 50 } }),
        api.get('/api/v1/apps/decision/choices'),
      ])
      programs.value = (Array.isArray(p) ? p : []).map(toProgram)
      runs.value = toPage(r, toRunInfo).items
      keep(c)
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
  }

  /** This app's runs and your choices again, without the programs: what the drive bar counts. */
  async function refresh(): Promise<void> {
    const [r, c] = await Promise.all([api.get('/api/v1/runs', { query: { app: 'decision', limit: 50 } }), api.get('/api/v1/apps/decision/choices')])
    runs.value = toPage(r, toRunInfo).items
    keep(c)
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

  /** The record, options and program a run was started with. */
  async function draft(runId: string): Promise<LaunchDraft> {
    return draftFromRun(await api.get('/api/v1/runs/{id}', { path: { id: runId } }))
  }

  return { programs, runs, choices, choosing, choiceError, status, error, load, refresh, loadChoices, choiceOf, choose, launch, draft }
})
