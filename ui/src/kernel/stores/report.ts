// One report of one run: load, human edit (new revision) and export links.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { toReport, type Report } from '../report/adapters'
import type { ReportEdit } from '../report/edit'
import { useKernelServices } from '../services'
import type { LoadStatus } from './apps'

export type ExportFormat = 'markdown' | 'pdf' | 'json'

function reportStoreSetup(runId: string, reportId: string) {
  const { api } = useKernelServices()
  const path = { path: { id: runId, report_id: reportId } }

  const report = shallowRef<Report | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const saving = ref(false)

  async function load(): Promise<void> {
    status.value = 'loading'
    error.value = null
    try {
      report.value = toReport(await api.get('/api/v1/runs/{id}/reports/{report_id}', path))
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      error.value = cause
      status.value = 'error'
    }
  }

  /** Sends a human edit; the server answers with the new revision. */
  async function save(edit: ReportEdit): Promise<Report> {
    saving.value = true
    try {
      const body = await api.put('/api/v1/runs/{id}/reports/{report_id}', { ...path, body: { structured: edit.structured_updates, sections: edit.section_updates, edited_by: 'user' } })
      report.value = toReport(body)
      return report.value
    } finally {
      saving.value = false
    }
  }

  function exportUrl(format: ExportFormat): string {
    return api.url('/api/v1/runs/{id}/export', { path: { id: runId }, query: { format, report_id: reportId } })
  }

  return { runId, reportId, report, status, error, saving, load, save, exportUrl }
}

export function useReportStore(runId: string, reportId: string) {
  return defineStore(`report:${runId}:${reportId}`, () => reportStoreSetup(runId, reportId))()
}

export type ReportStore = ReturnType<typeof useReportStore>
