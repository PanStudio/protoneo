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

/** One status for a job, combining the run and its report. */
export function jobStatus(job: Job): { status: string; label: string } {
  if (job.runStatus === 'failed') return { status: 'failed', label: 'Run failed' }
  if (job.runStatus === 'cancelled') return { status: 'cancelled', label: 'Cancelled' }
  if (job.runStatus !== 'completed') return { status: job.runStatus || 'running', label: job.runStatus === 'paused' ? 'Paused' : 'Deliberating' }
  if (job.reportError || job.status === 'report_failed' || job.report?.status === 'failed')
    return { status: 'failed', label: 'Report failed' }
  if (job.status === 'reporting' || job.report?.status === 'building') return { status: 'building', label: 'Writing report' }
  if (job.report?.status === 'partial') return { status: 'paused', label: 'Report incomplete' }
  return { status: 'completed', label: 'Report ready' }
}
