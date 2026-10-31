// Rules for the program import form: what the user may submit, and which
// field a server problem names, so the error sits next to the input it is about.
import type { ApiError } from '../../../kernel/api/problem'
import type { Program } from './store'

export const PROGRAM_ID = /^[a-z][a-z0-9_]*$/

export type ImportField = 'program_id' | 'name' | 'form_text' | 'cfp_text' | 'cfp_url' | 'base'

/** One line on what a base program brings to an import: its seats and how they deliberate. */
export function baseLine(base: Program): string {
  const assessors = base.panel.filter((r) => r.capabilities.includes('assess')).map((r) => r.display_role)
  const others = base.panel.filter((r) => !r.capabilities.includes('assess')).map((r) => r.display_role.toLowerCase())
  const phases = ((base.protocol.params?.phases ?? []) as { name: string }[]).map((x) => x.name.replace(/_/g, ' '))
  const tail = others.length ? `, plus ${others.join(' and ')}` : ''
  return `${assessors.length} assessors: ${assessors.join(', ')}${tail}.${phases.length ? ` Runs ${phases.join(', then ')}.` : ''}`
}

/** The message to show under the CFP URL input, or null when it is acceptable or empty. */
export function cfpUrlProblem(url: string): string | null {
  if (!url) return null
  return /^https?:\/\/\S+$/.test(url) ? null : 'Give a full http or https address with no spaces.'
}

/** The message to show under the program id input, or null when it is acceptable. */
export function programIdProblem(id: string, taken: readonly string[]): string | null {
  if (!id) return 'Give the program an id.'
  if (!PROGRAM_ID.test(id)) return 'Use lowercase letters, digits and underscores, starting with a letter.'
  if (taken.includes(id)) return `A program with id ${id} already exists.`
  return null
}

export interface ImportProblems {
  fields: Partial<Record<ImportField, string>>
  general: string | null
}

const FIELDS: ImportField[] = ['program_id', 'name', 'form_text', 'cfp_text', 'cfp_url', 'base']

/** Splits a problem+json body into per-field messages and one general message. */
export function importProblems(error: ApiError): ImportProblems {
  const fields: ImportProblems['fields'] = {}
  const rest: string[] = []
  const errors = Array.isArray(error.problem.errors) ? error.problem.errors.map(String) : []
  for (const line of errors) {
    const m = /^(?:body\.)?([a-z_]+)(?:\.[^:]*)?:\s*(.*)$/.exec(line)
    const field = m && (FIELDS as string[]).includes(m[1]!) ? (m[1] as ImportField) : null
    if (field) fields[field] = fields[field] ? `${fields[field]}; ${m![2]}` : m![2]!
    else rest.push(line)
  }
  const detail = error.detail ?? error.message
  if (!errors.length) {
    if (error.status === 409 && /program/i.test(detail)) fields.program_id = detail
    else if (/\bCFP\b|call for papers/i.test(detail)) fields.cfp_url = detail
    else if (/review form|linklings|form/i.test(detail)) fields.form_text = detail
    else if (/\bbase\b|built-in program/i.test(detail)) fields.base = detail
    else if (error.status >= 500) rest.push(`The server failed while importing (${detail}, HTTP ${error.status}). The server log names the cause.`)
    else rest.push(detail)
  }
  return { fields, general: rest.length ? rest.join('; ') : null }
}
