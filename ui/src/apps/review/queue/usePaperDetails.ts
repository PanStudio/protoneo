import { shallowRef, watch, type Ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { type PaperDetails, type PaperRow } from './papers'
import { useReviewStore } from '../store'
import { useQueueStore } from './store'

const ACTIVE_STAGES = new Set(['preparing', 'queued', 'panel', 'agenda', 'debate', 'drafting'])
const POOL = 3

export function usePaperDetails(rows: Ref<PaperRow[]>) {
  const queue = useQueueStore()
  const review = useReviewStore()
  const details = shallowRef<Record<string, PaperDetails>>({})
  const errors = shallowRef<Record<string, string>>({})
  const versions = new Map<string, string>()
  let generation = 0

  watch(rows, async (items, _, onCleanup) => {
    const current = ++generation
    onCleanup(() => generation++)
    // Rows come yours first (mergePapers), so their details come first.
    const pending = items.filter((item) => item.job_id && item.runId && (
      versions.get(item.job_id) !== `${item.stage}:${item.updated_at}`
      || ACTIVE_STAGES.has(item.stage)
    ))
    if (pending.length && !review.programs.length) await review.loadPrograms()
    if (current !== generation) return
    const formless = new Set(review.programs.filter((p) => !p.hasForm).map((p) => p.programId))
    const fetchOne = async (item: PaperRow) => {
      const ver = `${item.stage}:${item.updated_at}`
      try {
        const value = await queue.details(item.job_id!, item.runId!, ACTIVE_STAGES.has(item.stage) ? undefined : ver, !formless.has(item.program_id))
        if (current !== generation) return
        details.value = { ...details.value, [item.job_id!]: value }
        const next = { ...errors.value }
        delete next[item.job_id!]
        errors.value = next
        versions.set(item.job_id!, ver)
      } catch (cause) {
        if (!(cause instanceof ApiError)) throw cause
        if (current === generation) errors.value = { ...errors.value, [item.job_id!]: cause.detail ?? cause.message }
      }
    }
    // A small pool, each worker taking the next row as soon as its last one lands.
    let next = 0
    const worker = async () => {
      while (next < pending.length && current === generation) await fetchOne(pending[next++]!)
    }
    await Promise.all(Array.from({ length: Math.min(POOL, pending.length) }, worker))
  }, { immediate: true })

  return { details, detailErrors: errors }
}
