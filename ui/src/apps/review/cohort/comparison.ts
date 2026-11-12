import type { Job } from '../api'

type Value = number | string | boolean | null

export function compareDecisions(a: Value, b: Value): number {
  if (a === null) return b === null ? 0 : 1
  if (b === null) return -1
  if (typeof a === 'number' && typeof b === 'number') return b - a
  if (typeof a === 'boolean' && typeof b === 'boolean') return Number(b) - Number(a)
  return String(b).localeCompare(String(a), undefined, { numeric: true, sensitivity: 'base' })
}

function csvCell(value: Value): string {
  const text = String(value ?? '')
  const literal = typeof value === 'string' && /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
  return `"${literal.replace(/"/g, '""')}"`
}

export function decisionsCsv(jobs: readonly Job[], criteria: readonly { id: string; title: string }[]): string {
  const header = ['title', 'role', ...criteria.map((c) => c.title), 'label', 'job_id']
  const rows = jobs.map((j) => [
    j.title, j.role, ...criteria.map((c) => j.decisions.find((d) => d.criterionId === c.id)?.value ?? null),
    j.decisions[0]?.label ?? '', j.jobId,
  ])
  return [header, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n')
}
