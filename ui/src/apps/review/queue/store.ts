// The program queue's server calls. Types come from the generated API schema.
import { defineStore } from 'pinia'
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

  /**
   * The Papers row details of many jobs in one read: the run, its stances and the
   * worksheet's standing (null without a review form). ``versions`` names the version
   * each job was seen at; one already read at that version answers from the cache.
   */
  async function detailsMany(jobIds: string[], versions: Record<string, string | undefined> = {}): Promise<{ details: Record<string, PaperDetails>; errors: Record<string, string> }> {
    const details: Record<string, PaperDetails> = {}
    const missing: string[] = []
    for (const jobId of jobIds) {
      const hit = versions[jobId] ? detailCache.get(`${jobId}:${versions[jobId]}`) : undefined
      if (hit) details[jobId] = hit
      else missing.push(jobId)
    }
    if (!missing.length) return { details, errors: {} }
    const body = await api.get(`${R}/queue/details`, { query: { job_id: missing } })
    for (const [jobId, raw] of Object.entries(body.details)) {
      const value = { run: toRunInfo(raw.run), state: toSnapshot(raw.state), worksheet: raw.worksheet ? toWorksheet(raw.worksheet) : null }
      details[jobId] = value
      if (versions[jobId]) detailCache.set(`${jobId}:${versions[jobId]}`, value)
    }
    return { details, errors: body.errors }
  }

  return { view, overview, papers, scan, upload, start, retry, jobs, detailsMany }
})
