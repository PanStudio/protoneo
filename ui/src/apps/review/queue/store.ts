// The program queue's server calls. Types come from the generated API schema.
import { defineStore } from 'pinia'
import { useKernelServices } from '../../../kernel/services'
import type { QueueOverview, QueueView, ScanReport } from './format'

const R = '/api/v1/apps/review'

export const useQueueStore = defineStore('app-review-queue', () => {
  const { api } = useKernelServices()

  async function view(programId: string): Promise<QueueView> {
    return api.get(`${R}/programs/{program_id}/queue`, { path: { program_id: programId } })
  }

  async function overview(): Promise<QueueOverview> {
    return api.get(`${R}/queue/overview`)
  }

  async function scan(programId: string): Promise<ScanReport> {
    return api.post(`${R}/programs/{program_id}/packets/scan`, { path: { program_id: programId } })
  }

  async function upload(programId: string, files: { file: File; path: string }[]): Promise<ScanReport> {
    const form = new FormData()
    // The file name carries the relative path so the server can tell packet folders apart.
    for (const f of files) form.append('files', f.file, f.path)
    return api.upload(`${R}/programs/{program_id}/packets/upload`, form, { path: { program_id: programId } })
  }

  async function start(programId: string, submissionIds: string[]): Promise<void> {
    await api.post(`${R}/programs/{program_id}/queue/start`, {
      path: { program_id: programId },
      body: { submission_ids: submissionIds },
    })
  }

  async function retry(programId: string, submissionId: string): Promise<QueueView> {
    return api.post(`${R}/programs/{program_id}/queue/retry`, {
      path: { program_id: programId },
      body: { submission_id: submissionId },
    })
  }

  return { view, overview, scan, upload, start, retry }
})
