// Display rules for review app values: roles, job states and stop reasons.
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
  awaiting_human: { status: 'awaiting_human', label: 'Waiting for you' },
  failed: { status: 'failed', label: 'Run failed' },
  cancelled: { status: 'cancelled', label: 'Cancelled' },
}

/** Every label jobStatus can return, in the order a filter lists them. */
export const JOB_STATE_LABELS = [
  'Queued',
  'Deliberating',
  'Paused',
  'Waiting for you',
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

const REPORTS: Record<string, { label: string; hint: string }> = {
  author_report: { label: 'Author report', hint: 'What an author needs before submitting or revising, with the evidence behind each point.' },
  reviewer_report: { label: 'Reviewer report', hint: "A committee review in the reviewer's voice. With a review form, each text question is one section in the venue's wording; ratings come from the panel's decisions." },
}

export function reportLabel(templateId: string): { label: string; hint: string } {
  return REPORTS[templateId] ?? { label: templateId.replace(/_/g, ' '), hint: '' }
}
