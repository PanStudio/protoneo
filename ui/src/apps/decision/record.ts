// The decision record of a run (the adr_review report): whether it exists, is
// being written, or failed, and the call that has the writer draft it. The run
// page reads this to say whose move it is; the report renders what it holds.
import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref, type UnwrapNestedRefs } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import { toReport, type Report } from '../../kernel/report/adapters'
import { useKernelServices } from '../../kernel/services'
import { useReportStore } from '../../kernel/stores/report'
import { ADR_TEMPLATE } from './api'

export function useAdrRecord(runId: Ref<string>, finished: Ref<boolean>) {
  const { api } = useKernelServices()
  const latest = shallowRef<Report | null>(null)
  const checked = ref(false)
  const building = ref(false)
  const failure = ref<string | null>(null)
  let timer: ReturnType<typeof setTimeout> | null = null
  // The revision a rebuild replaces, so polling waits for the new one.
  let previousId: string | null = null

  const store = computed(() => (latest.value && latest.value.status !== 'building' ? useReportStore(runId.value, latest.value.reportId) : null))
  const report = computed(() => store.value?.report ?? null)
  const busy = computed(() => building.value || latest.value?.status === 'building' || (!!latest.value && !report.value))

  async function refresh(): Promise<void> {
    try {
      const body = (await api.get('/api/v1/runs/{id}/reports', { path: { id: runId.value } })) as { items?: unknown[] }
      latest.value = (body.items ?? []).map(toReport).find((r) => r.templateId === ADR_TEMPLATE) ?? null
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      failure.value = cause.detail ?? cause.message
    }
    checked.value = true
    const waiting = building.value && (!latest.value || latest.value.status === 'building' || latest.value.reportId === previousId)
    if (waiting) timer = setTimeout(() => void refresh(), 1500)
    else building.value = false
  }

  async function build(): Promise<void> {
    failure.value = null
    building.value = true
    try {
      const body = await api.post('/api/v1/runs/{id}/reports', { path: { id: runId.value }, body: { template_id: ADR_TEMPLATE } })
      previousId = (body as { previous_report_id?: string | null }).previous_report_id ?? null
    } catch (cause) {
      building.value = false
      if (!(cause instanceof ApiError)) throw cause
      failure.value = cause.detail ?? cause.message
      return
    }
    latest.value = null
    await refresh()
  }

  watch(
    () => [runId.value, finished.value] as const,
    ([, done]) => {
      if (done) void refresh()
    },
    { immediate: true },
  )
  watch(store, (s) => {
    if (s && s.status === 'idle') void s.load()
  })
  onBeforeUnmount(() => {
    if (timer) clearTimeout(timer)
  })

  return { latest, checked, building, failure, store, report, busy, refresh, build }
}

/** The record as the run page hands it down: its refs unwrapped. */
export type AdrRecord = UnwrapNestedRefs<ReturnType<typeof useAdrRecord>>
