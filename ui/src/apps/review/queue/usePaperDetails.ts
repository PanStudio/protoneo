import { shallowRef, watch, type Ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { type PaperDetails, type PaperRow } from './papers'
import { useQueueStore } from './store'

export function usePaperDetails(rows: Ref<PaperRow[]>) {
  const queue = useQueueStore()
  const details = shallowRef<Record<string, PaperDetails>>({})
  const errors = shallowRef<Record<string, string>>({})
  const versions = new Map<string, string>()
  const fetchedAt = new Map<string, number>()
  let generation = 0

  watch(rows, async (items, _, onCleanup) => {
    const current = ++generation
    onCleanup(() => generation++)
    const pending = items.filter((item) => item.job_id && item.runId && (
      versions.get(item.job_id) !== `${item.stage}:${item.updated_at}`
      || Date.now() - (fetchedAt.get(item.job_id) ?? 0) > 15_000
      || ['panel', 'agenda', 'debate', 'drafting'].includes(item.stage)
    ))
    for (let i = 0; i < pending.length && current === generation; i += 4) {
      await Promise.all(pending.slice(i, i + 4).map(async (item) => {
        try {
          const value = await queue.details(item.job_id!, item.runId!)
          if (current !== generation) return
          details.value = { ...details.value, [item.job_id!]: value }
          const next = { ...errors.value }
          delete next[item.job_id!]
          errors.value = next
          versions.set(item.job_id!, `${item.stage}:${item.updated_at}`)
          fetchedAt.set(item.job_id!, Date.now())
        } catch (cause) {
          if (!(cause instanceof ApiError)) throw cause
          if (current === generation) errors.value = { ...errors.value, [item.job_id!]: cause.detail ?? cause.message }
        }
      }))
    }
  }, { immediate: true })

  return { details, detailErrors: errors }
}
