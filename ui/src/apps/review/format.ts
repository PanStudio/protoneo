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

const REPORTS: Record<string, { label: string; hint: string }> = {
  author_report: { label: 'Author report', hint: 'What an author needs before submitting or revising, with the evidence behind each point.' },
  reviewer_report: { label: 'Reviewer report', hint: "A committee review in the reviewer's voice. With a review form, each text question is one section in the venue's wording; ratings come from the panel's decisions." },
}

export function reportLabel(templateId: string): { label: string; hint: string } {
  return REPORTS[templateId] ?? { label: templateId.replace(/_/g, ' '), hint: '' }
}
