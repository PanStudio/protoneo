import { shallowRef, watch, type Ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { type PaperDetails, type PaperRow } from './papers'
import { useQueueStore } from './store'

const ACTIVE_STAGES = new Set(['preparing', 'queued', 'panel', 'agenda', 'debate', 'drafting'])
// One read per chunk of rows. Rows come yours first (mergePapers), so theirs land first.
const CHUNK = 50

export function usePaperDetails(rows: Ref<PaperRow[]>) {
  const queue = useQueueStore()
  const details = shallowRef<Record<string, PaperDetails>>({})
  const errors = shallowRef<Record<string, string>>({})
  const versions = new Map<string, string>()
  let generation = 0

  watch(rows, async (items, _, onCleanup) => {
    const current = ++generation
    onCleanup(() => generation++)
    const pending = items.filter((item) => item.job_id && item.runId && (
      versions.get(item.job_id) !== `${item.stage}:${item.updated_at}`
      || ACTIVE_STAGES.has(item.stage)
    ))
    for (let start = 0; start < pending.length && current === generation; start += CHUNK) {
      const chunk = pending.slice(start, start + CHUNK)
      const seen = new Map(chunk.map((item) => [item.job_id!, `${item.stage}:${item.updated_at}`]))
      // A live row is read afresh; a settled one may answer from the store's cache.
      const cacheable = Object.fromEntries(chunk.map((item) => [item.job_id!, ACTIVE_STAGES.has(item.stage) ? undefined : seen.get(item.job_id!)]))
      try {
        const got = await queue.detailsMany([...seen.keys()], cacheable)
        if (current !== generation) return
        details.value = { ...details.value, ...got.details }
        const next = { ...errors.value, ...got.errors }
        for (const jobId of Object.keys(got.details)) {
          delete next[jobId]
          versions.set(jobId, seen.get(jobId)!)
        }
        errors.value = next
      } catch (cause) {
        if (!(cause instanceof ApiError)) throw cause
        const failed = Object.fromEntries([...seen.keys()].map((jobId) => [jobId, cause.detail ?? cause.message]))
        if (current === generation) errors.value = { ...errors.value, ...failed }
      }
    }
  }, { immediate: true })

  return { details, detailErrors: errors }
}
