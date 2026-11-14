// Display rules for review app values: roles, job states and stop reasons.
import { runWords } from '../../kernel/run/display'
import { ROLES, type Job } from './api'

export function roleLabel(role: string): string {
  return ROLES.find((r) => r.id === role)?.label ?? role
}

const KIND_LABELS: Record<string, string> = {
  venue: 'Venue',
  self_check: 'Self-check',
  advisor: 'Advisor',
  course: 'Course',
  proposal: 'Proposal',
  internal: 'Internal',
}

export function kindLabel(kind: string): string {
  return KIND_LABELS[kind] ?? kind
}

const RUN_STATES: Record<string, { status: string; label: string }> = {
  created: { status: 'queued', label: 'Queued' },
  queued: { status: 'queued', label: 'Queued' },
  running: { status: 'running', label: 'Deliberating' },
  paused: { status: 'paused', label: 'Paused' },
  awaiting_human: { status: 'awaiting_human', label: 'Waiting on you' },
  failed: { status: 'failed', label: 'Run failed' },
  cancelled: { status: 'cancelled', label: 'Cancelled' },
}

/** Every label jobStatus can return, in the order a filter lists them. */
export const JOB_STATE_LABELS = [
  'Queued',
  'Deliberating',
  'Paused',
  'Waiting on you',
  'Writing report',
  'Report ready',
  'Report incomplete',
  'Report failed',
  'Completed',
  'Run failed',
  'Cancelled',
]

/** One status for a job, combining the run and its report. `status` keys PStatus's tone. */
export function jobStatus(job: Job): { status: string; label: string } {
  const run = RUN_STATES[job.runStatus || 'running']
  if (job.runStatus !== 'completed') return run ?? { status: job.runStatus, label: 'Deliberating' }
  if (job.status === 'reporting' || job.report?.status === 'building') return { status: 'building', label: 'Writing report' }
  if (job.status === 'report_failed' || job.reportError || job.report?.status === 'failed') return { status: 'failed', label: 'Report failed' }
  if (job.report?.status === 'partial') return { status: 'paused', label: 'Report incomplete' }
  if (!job.report && !job.reportTemplate) return { status: 'completed', label: 'Completed' }
  return { status: 'completed', label: 'Report ready' }
}

/** jobStatus as a row says it: a stopped job says why, in the words Papers and Runs use. */
export function jobWords(job: Job): { status: string; label: string } {
  const state = jobStatus(job)
  if (job.runStatus === 'failed') return { ...state, label: runWords('failed', job.runError, job.stopReason).label ?? 'Stopped' }
  if (job.runStatus === 'cancelled') return { ...state, label: runWords('cancelled').label! }
  if (state.label === 'Report failed') return { ...state, label: 'Stopped: the report failed' }
  return state
}

const STOP_FILTERS: Record<string, string> = { 'Run failed': 'Stopped in the run', 'Report failed': 'Stopped in the report', Cancelled: 'Cancelled by you' }

/** A JOB_STATE_LABELS entry as the state filter shows it; the label stays the URL value. */
export const stateWord = (label: string): string => STOP_FILTERS[label] ?? label

const REPORTS: Record<string, { label: string; hint: string }> = {
  author_report: { label: 'Author report', hint: 'What an author needs before submitting or revising, with the evidence behind each point.' },
  reviewer_report: { label: 'Reviewer report', hint: "A committee review in the reviewer's voice. With a review form, each text question is one section in the venue's wording; ratings come from the panel's decisions." },
}

export function reportLabel(templateId: string): { label: string; hint: string } {
  return REPORTS[templateId] ?? { label: templateId.replace(/_/g, ' '), hint: '' }
}
