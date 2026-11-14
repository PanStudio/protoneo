// One review job as its page holds it: read, polled while it moves, with the
// progress of your review form. RouterView reuses the page from one job to the
// next, so when the id changes nothing of the last job carries over (its 404,
// its failure, its form), and a read that lands after the move is dropped.
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import type { Job } from '../api'
import type { Worksheet } from '../worksheet/api'
import type { SheetState } from './stages'

export interface JobReads {
  job: (jobId: string) => Promise<Job>
  worksheet: (jobId: string) => Promise<Worksheet>
}

export interface JobHooks {
  /** Each time the job is read: warm what the open view needs. */
  loaded?: (job: Job) => void
  /** The page moved to another job: let go of the last one's run. */
  reset?: () => void
}

const ENDED = ['completed', 'failed', 'cancelled']

export function sheetState(sheet: Worksheet): SheetState {
  const required = sheet.fields.filter((f) => f.required)
  return { status: sheet.status, required: required.length, mine: required.filter((f) => !sheet.missing.includes(f.fieldId)).length }
}

export function useJob(jobId: () => string, reads: JobReads, hooks: JobHooks = {}) {
  const job = shallowRef<Job | null>(null)
  const failure = ref<string | null>(null)
  const missing = ref(false)
  const sheet = shallowRef<SheetState | null>(null)
  const sheetRead = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null

  const building = computed(() => !!job.value && (job.value.status === 'reporting' || job.value.reports.some((r) => r.status === 'building')))
  const settled = computed(() => !!job.value && !building.value && ENDED.includes(job.value.runStatus))

  function stop(): void {
    if (timer) clearTimeout(timer)
    timer = null
  }

  // The form is the reviewer's, and only once the panel has finished.
  async function loadSheet(id: string): Promise<void> {
    if (job.value?.role !== 'reviewer' || job.value.runStatus !== 'completed') {
      sheetRead.value = true
      return
    }
    let next: SheetState | null = null
    try {
      next = sheetState(await reads.worksheet(id))
    } catch {
      next = null
    }
    if (id !== jobId()) return
    sheet.value = next
    sheetRead.value = true
  }

  async function refresh(): Promise<void> {
    const id = jobId()
    stop()
    try {
      const next = await reads.job(id)
      if (id !== jobId()) return
      job.value = next
      failure.value = null
      missing.value = false
      hooks.loaded?.(next)
      if (!sheet.value) void loadSheet(id)
    } catch (cause) {
      if (id !== jobId()) return
      missing.value = !job.value && cause instanceof ApiError && cause.status === 404
      failure.value = cause instanceof ApiError ? cause.message : String(cause)
    }
    stop()
    if (!settled.value && !missing.value) timer = setTimeout(() => void refresh(), building.value ? 8000 : 3000)
  }

  /** A report event came in. Only a job still moving can learn from it: a settled
   * job hears its run's history replayed when the page opens, and re-reading
   * it then would only compete with the paper for the server. */
  function heard(): void {
    if (!settled.value) void refresh()
  }

  function reset(): void {
    stop()
    job.value = null
    failure.value = null
    missing.value = false
    sheet.value = null
    sheetRead.value = false
    hooks.reset?.()
  }

  watch(
    jobId,
    (_, before) => {
      if (before !== undefined) reset()
      void refresh()
    },
    { immediate: true },
  )
  onScopeDispose(stop)

  return {
    job,
    failure,
    missing,
    sheet,
    sheetRead,
    building,
    settled,
    refresh,
    heard,
    showSheet: (next: Worksheet) => void (sheet.value = sheetState(next)),
  }
}
