import type { LedgerSnapshot, RunInfo } from '../../../kernel/run/adapters'
import { runWords } from '../../../kernel/run/display'
import type { Job } from '../api'
import type { Worksheet } from '../worksheet/api'
import { formatWhen } from '../../../kernel/ui/status'
import { quietCaps } from '../../../kernel/record/label'
import { contested, headline, spreadText, stageStatus, type QueueItem, type Stage } from './format'

export interface PaperRow extends QueueItem {
  packet: boolean
  runId: string | null
  runStatus: string | null
  /** Nothing to fill and sign: an author's row, or a reviewer's on a program with no
   *  review form. The report is theirs to read. */
  reportOnly?: boolean
}

export interface PaperDetails {
  run: RunInfo
  state: LedgerSnapshot
  worksheet: Worksheet | null
}

export function jobStage(job: Job): Stage {
  if (['failed', 'cancelled'].includes(job.runStatus) || job.reportError || job.report?.status === 'failed') return 'failed'
  if (job.runStatus === 'awaiting_human') return 'agenda'
  if (['created', 'queued'].includes(job.runStatus)) return 'queued'
  if (job.runStatus !== 'completed') return 'panel'
  if (job.status === 'reporting' || job.report?.status === 'building') return 'drafting'
  return job.reviewDone ? 'exported' : 'your_review'
}

function fromJob(job: Job): PaperRow {
  const stage = jobStage(job)
  const href = `/review/jobs/${job.jobId}`
  // An author reads the report; the workspace calls that tab Report, not Your review.
  // A reviewer whose program has no review form has nothing to fill or sign either.
  const reportOnly = job.role !== 'reviewer' || !job.hasForm
  const reads = stage === 'your_review' && reportOnly
  // A stopped panel has nothing more to read than its record; Add papers reopens the
  // checked submission so the panel can be started again.
  const again = ['failed', 'cancelled'].includes(job.runStatus) && !!job.submissionId
  return {
    submission_id: job.submissionId || job.sourceIds[0] || job.jobId,
    program_id: job.programId, packet_key: '', title: job.title, track: null,
    stage, needs_you: stage === 'agenda' || (stage === 'your_review' && !reads) || job.runStatus === 'paused',
    next_action: reads ? { kind: 'open_review', label: 'Read the report', href: `${href}?tab=report` }
      : stage === 'exported' ? { kind: 'open_review', label: 'Open your review', href: `${href}?tab=review` }
      : again ? { kind: 'start', label: 'Start again', href: startAgain(job) }
      : { kind: 'open_paper', label: 'Open paper', href },
    job_id: job.jobId, decisions: job.decisions.map((d) => ({
      criterion_id: d.criterionId, title: d.title, value: d.value, label: d.label,
      spread: null, decided: true, scale_min: null, scale_max: null,
    })),
    your_scores: [], started_at: job.createdAt, updated_at: job.createdAt ?? '',
    error: job.runError || job.reportError, packet: false, runId: job.runId, runStatus: job.runStatus, reportOnly,
  }
}

/** Add papers with a stopped job's program and checked submission chosen again. */
export function startAgain(job: Pick<Job, 'programId' | 'submissionId'>): string {
  return `/review/new?${new URLSearchParams({ program: job.programId, submission: job.submissionId })}`
}

/** Packet queues omit ordinary intake jobs. Join by the paper, not by the run. */
export function mergePapers(packets: readonly QueueItem[], jobs: readonly Job[]): PaperRow[] {
  const identity = (job: Job) => `${job.programId}:${job.sourceIds[0] || job.submissionId || job.jobId}`
  const latest = new Map<string, Job>()
  for (const job of [...jobs].sort((a, b) => (b.createdAt ?? '').localeCompare(a.createdAt ?? ''))) {
    const key = identity(job)
    if (!latest.has(key)) latest.set(key, job)
  }
  const rows = new Map<string, PaperRow>()
  for (const [key, job] of latest) rows.set(key, fromJob(job))
  for (const packet of packets) {
    const job = jobs.find((j) => j.jobId === packet.job_id) ?? jobs.find((j) => j.submissionId === packet.submission_id)
    const key = job ? identity(job) : `${packet.program_id}:${packet.submission_id}`
    if (job && rows.get(key)?.job_id !== packet.job_id) continue
    rows.set(key, { ...packet, packet: true, runId: job?.runId ?? null, runStatus: job?.runStatus ?? null })
  }
  return [...rows.values()].sort((a, b) => Number(b.needs_you) - Number(a.needs_you) || b.updated_at.localeCompare(a.updated_at))
}

export function ownership(worksheet: Worksheet): { yours: number; total: number } {
  const required = worksheet.fields.filter((f) => f.required)
  // The workspace's count: a confirmed answer is yours, whether you typed it or took the panel's draft.
  return { yours: required.filter((f) => f.confirmed).length, total: required.length }
}

export function withPaperDetails(item: PaperRow, details?: PaperDetails): PaperRow {
  if (!details) return item
  const sheet = details.worksheet
  // Without a venue form, signing writes the signed review: that is the export.
  if (sheet?.status === 'exported' || (sheet?.approval?.current && !sheet.packetKey)) return { ...item, stage: 'exported', needs_you: false, runStatus: details.run.status }
  return { ...item, runStatus: details.run.status, needs_you: item.needs_you || details.run.status === 'paused' }
}

/** Your signature on a review, in the words its bar uses: when you signed, or that it changed since. */
export function signatureWords(sheet: Worksheet | null, now: Date = new Date()): { text: string; current: boolean } | null {
  const approval = sheet?.approval
  if (!approval) return null
  if (!approval.current) return { text: 'Changed since you signed', current: false }
  const when = formatWhen(approval.at, now).replace(/^(Today|Yesterday)/, (w) => w.toLowerCase())
  return { text: when ? `Signed ${when}` : 'Signed', current: true }
}

/** The panel's open cruxes, less the ones you have ruled on, counted as the review does. */
export function cruxTally(details: PaperDetails): { open: number; ruled: number } {
  const sheet = details.worksheet
  if (!sheet) return { open: details.state.cruxes.length, ruled: 0 }
  const ids = new Set([...sheet.cruxes, ...Object.keys(sheet.rulings)])
  const ruled = [...ids].filter((id) => sheet.rulings[id]).length
  return { open: ids.size - ruled, ruled }
}

export function paperAction(item: QueueItem, details?: PaperDetails): QueueItem['next_action'] {
  const href = item.job_id ? `/review/jobs/${item.job_id}` : item.next_action.href
  if (item.stage === 'agenda') return { kind: 'open_agenda', label: 'Pick the agenda', href: `${href}?tab=agenda` }
  if (details?.worksheet) {
    const remaining = details.worksheet.missing.length
    // Once the form is exported the workspace asks nothing more, so neither does the row.
    if (item.stage === 'exported') return { kind: 'open_review', label: 'Open your review', href: `${href}?tab=review` }
    if (item.stage === 'your_review') {
      const review = `${href}?tab=review`
      if (remaining) return { kind: 'open_review', label: `Confirm ${remaining} answer${remaining === 1 ? '' : 's'}`, href: review }
      const approval = details.worksheet.approval
      if (approval?.current) return { kind: 'download', label: 'Export the form', href: review }
      return { kind: 'open_review', label: approval ? 'Sign again' : 'Sign the review', href: review }
    }
  }
  if (item.stage === 'your_review' && !item.next_action.href?.endsWith('?tab=report')) return { kind: 'open_review', label: 'Open your review', href: `${href}?tab=review` }
  return item.next_action
}

/** Why a paper waits on you, in a few words: Home sets it under the action. */
export function paperWhy(item: PaperRow): string | null {
  if (item.runStatus === 'paused') return 'You paused the panel'
  if (item.stage === 'agenda') return 'The panel has read it and waits for your agenda'
  if (item.stage === 'your_review') return 'The panel has written its report'
  return null
}

export function scoreSummary(item: QueueItem, details?: PaperDetails) {
  const decision = item.decisions[0]
  const criterion = details?.run.criteria.find((c) => c.criterionId === decision?.criterion_id)
    ?? details?.run.criteria.find((c) => c.scale.kind === 'ordinal' || c.scale.kind === 'numeric')
  const criterionId = decision?.criterion_id ?? criterion?.criterionId
  const min = criterion?.scale.min ?? decision?.scale_min
  const max = criterion?.scale.max ?? decision?.scale_max
  const values = Object.entries(details?.state.stances ?? {}).flatMap(([id, stances]) => {
    const participant = details?.run.participants.find((p) => p.participantId === id)
    const value = criterionId ? stances[criterionId]?.value : null
    if (participant?.kind !== 'ai' || typeof value !== 'number' || !Number.isFinite(value)) return []
    return [{ who: participant.role, value, series: details!.run.participants.indexOf(participant) + 1 }]
  })
  const mine = item.your_scores.find((s) => s.criterion_id === criterionId)?.value
  return {
    values, min, max, label: decision?.title ?? criterion?.title ?? 'Panel scores',
    mine: typeof mine === 'number' ? mine : undefined,
    available: min !== null && min !== undefined && max !== null && max !== undefined && max > min && values.length > 0,
  }
}

const STAGE_NUMBER: Record<Stage, number> = {
  preparing: 0, ready: 4, queued: 4, panel: 4, agenda: 5,
  debate: 6, drafting: 7, your_review: 8, exported: 9, failed: 0,
}

export function paperStatus(item: PaperRow): { status: string; label: string } {
  if (item.runStatus === 'paused') return { status: 'paused', label: 'Paused' }
  // The job page says the same: an author's stage 8 is a finished report, not a task.
  return item.reportOnly && item.stage === 'your_review' ? { status: 'completed', label: 'Report ready' } : stageStatus(item.stage)
}

export function stageSummary(item: QueueItem & { runStatus?: string | null; packet?: boolean; reportOnly?: boolean }): string {
  if (item.runStatus === 'paused') return 'Paused · Waiting on you'
  if (item.reportOnly && item.stage === 'your_review') return 'Stage 8 of 9 · Report ready'
  if (item.stage === 'panel' && item.packet === false) return 'Panel in progress'
  const n = STAGE_NUMBER[item.stage]
  const label = {
    preparing: 'Preparing the paper', ready: 'Ready for the panel', queued: 'Panel queued',
    panel: 'Panel at work', agenda: 'Waiting on you', debate: 'Debate',
    drafting: 'Synthesis', your_review: 'Your review', exported: 'Exported', failed: 'Stopped',
  }[item.stage]
  return n ? `Stage ${n} of 9 · ${label}` : label
}

/** Who the paper is with: you, the panel, nobody (it stopped), or it is done. */
export type PaperGroup = 'yours' | 'panel' | 'stopped' | 'done'

/** Why a stopped paper stopped, in the words its run's pages use. */
export function stoppedWords(item: PaperRow): string {
  if (item.runStatus === 'cancelled') return runWords('cancelled').label!
  if (item.runStatus === 'completed') return 'Stopped: the report failed'
  return item.error ? (runWords('failed', item.error).label ?? 'Stopped') : 'Stopped'
}

export function paperGroup(item: PaperRow): PaperGroup {
  if (item.needs_you) return 'yours'
  if (item.stage === 'failed') return 'stopped'
  if (item.stage === 'exported' || (item.reportOnly && item.stage === 'your_review')) return 'done'
  return 'panel'
}

/** One line on a paper for a ledger row's glance: what the Stage column does
 *  not already say. The panel's headline reading with a split worth seeing,
 *  and when the paper last moved. */
export function paperGlance(item: PaperRow, now: Date = new Date()): string {
  const d = headline(item)
  const when = formatWhen(item.updated_at, now).replace(/^(Today|Yesterday)/, (w) => w.toLowerCase())
  if (d && d.value !== null && d.value !== undefined) {
    // A venue's scale label runs on after a colon ("2. Weak reject: I have concerns..."); its name is enough here.
    const reading = quietCaps(d.label?.split(':')[0]?.trim() ?? '') || (typeof d.value === 'number' && d.scale_max !== null ? `${d.value} of ${d.scale_max}` : String(d.value))
    const lead = `Panel ${d.decided ? 'settled on' : 'leans'} ${reading} for ${d.title}${contested(d) ? `, seats ${spreadText(d)} apart` : ''}`
    return when ? `${lead} · moved ${when}` : lead
  }
  if (when) return `Moved ${when}`
  return item.stage === 'failed' ? 'The panel left no reading' : 'No reading from the panel yet'
}
