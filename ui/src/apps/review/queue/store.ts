// The program queue's server calls. Types come from the generated API schema.
import { defineStore } from 'pinia'
import { ApiError } from '../../../kernel/api/problem'
import { toRunInfo, toSnapshot } from '../../../kernel/run/adapters'
import { useKernelServices } from '../../../kernel/services'
import { items, toJob, type Job } from '../api'
import { toWorksheet } from '../worksheet/api'
import type { QueueOverview, QueueView, ScanReport } from './format'
import { mergePapers, type PaperDetails, type PaperRow } from './papers'

const R = '/api/v1/apps/review'
const OVERVIEW_TTL_MS = 1500

export const useQueueStore = defineStore('app-review-queue', () => {
  const { api } = useKernelServices()
  let cachedOverview: { at: number; value: QueueOverview } | null = null
  const detailCache = new Map<string, PaperDetails>()

  async function view(programId: string): Promise<QueueView> {
    return api.get(`${R}/programs/{program_id}/queue`, { path: { program_id: programId } })
  }

  let overviewInFlight: Promise<QueueOverview> | null = null

  /** The nav badge, the waiting list and Papers ask at once; they share one read. */
  async function overview(force = false): Promise<QueueOverview> {
    if (!force && cachedOverview && Date.now() - cachedOverview.at < OVERVIEW_TTL_MS) {
      return cachedOverview.value
    }
    if (!force && overviewInFlight) return overviewInFlight
    // Stamped when the read starts: a cached answer is never older than its age says.
    const at = Date.now()
    const read = api.get(`${R}/queue/overview`).then((value) => {
      cachedOverview = { at, value }
      return value
    })
    overviewInFlight = read
    try {
      return await read
    } finally {
      if (overviewInFlight === read) overviewInFlight = null
    }
  }

  let papersInFlight: Promise<PaperRow[]> | null = null
  let cachedPapers: { at: number; value: PaperRow[] } | null = null

  /** Every paper, joined the way Papers joins them: each packet program's rows
   * and the intake jobs no packet lists. The nav badge, the drive bar, Home and
   * Papers count from this one join, so they agree. */
  async function papers(): Promise<PaperRow[]> {
    if (cachedPapers && Date.now() - cachedPapers.at < OVERVIEW_TTL_MS) return cachedPapers.value
    if (papersInFlight) return papersInFlight
    const at = Date.now()
    const read = (async () => {
      const [next, records] = await Promise.all([overview(), jobs()])
      const views = await Promise.all(next.programs.map((p) => view(p.program.program_id)))
      const value = mergePapers(views.flatMap((v) => v.items), records)
      cachedPapers = { at, value }
      return value
    })()
    papersInFlight = read
    try {
      return await read
    } finally {
      if (papersInFlight === read) papersInFlight = null
    }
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

  async function jobs(): Promise<Job[]> {
    return items(await api.get(`${R}/jobs`), toJob)
  }

  // A program without a review form has no worksheet; the backend answers 409.
  async function details(jobId: string, runId: string, version?: string, withForm = true): Promise<PaperDetails> {
    const cacheKey = version ? `${jobId}:${version}` : ''
    if (cacheKey && detailCache.has(cacheKey)) return detailCache.get(cacheKey)!
    const worksheet = async () => {
      try {
        return toWorksheet(await api.get(`${R}/jobs/{job_id}/worksheet`, { path: { job_id: jobId } }))
      } catch (cause) {
        if (cause instanceof ApiError && cause.status === 409) return null
        throw cause
      }
    }
    const [run, state, form] = await Promise.all([
      api.get('/api/v1/runs/{id}', { path: { id: runId } }),
      api.get('/api/v1/runs/{id}/state', { path: { id: runId } }),
      withForm ? worksheet() : null,
    ])
    const value = { run: toRunInfo(run), state: toSnapshot(state), worksheet: form }
    if (cacheKey) detailCache.set(cacheKey, value)
    return value
  }

  return { view, overview, papers, scan, upload, start, retry, jobs, details }
})
