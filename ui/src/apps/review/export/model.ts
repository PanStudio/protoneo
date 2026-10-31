// The venue form export: shapes of the preview and fill bodies, where each
// answer comes from, and what still blocks the download.
type Json = Record<string, unknown>
const obj = (v: unknown): Json => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Json) : {})
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const str = (v: unknown, d = ''): string => (typeof v === 'string' ? v : d)

export type Answer = string | boolean
export type Origin = 'ledger' | 'report' | 'human'

export interface FormField {
  fieldId: string
  question: string
  instructions: string
  kind: 'choice' | 'text' | 'confirm'
  required: boolean
  options: string[]
  /** Who is meant to answer: the panel's decision, the report writer, or the person. */
  source: 'criterion' | 'section' | 'human'
  value: Answer | null
  origin: Origin | null
}

export interface FormPreview {
  blocks: { submission: string; title: string | null }[]
  submission: string | null
  fields: FormField[]
  missing: string[]
}

export interface FilledForm {
  submission: string
  filename: string
  text: string
}

function toField(raw: unknown): FormField {
  const o = obj(raw)
  const value = o.value
  return {
    fieldId: str(o.field_id),
    question: str(o.question, str(o.field_id)),
    instructions: str(o.instructions),
    kind: (['choice', 'text', 'confirm'].includes(str(o.kind)) ? o.kind : 'text') as FormField['kind'],
    required: o.required === true,
    options: list(o.options).map(String),
    source: (['criterion', 'section', 'human'].includes(str(o.source)) ? o.source : 'human') as FormField['source'],
    value: typeof value === 'string' || typeof value === 'boolean' ? value : null,
    origin: (['ledger', 'report', 'human'].includes(str(o.origin)) ? o.origin : null) as Origin | null,
  }
}

export function toPreview(body: unknown): FormPreview {
  const o = obj(body)
  return {
    blocks: list(o.blocks).map((b) => ({ submission: str(obj(b).submission), title: typeof obj(b).title === 'string' ? (obj(b).title as string) : null })),
    submission: typeof o.submission === 'string' && o.submission ? o.submission : null,
    fields: list(o.fields).map(toField),
    missing: list(o.missing).map(String),
  }
}

export function toFilled(body: unknown): FilledForm {
  const o = obj(body)
  return { submission: str(o.submission), filename: str(o.filename, 'offline_review.txt'), text: str(o.text) }
}

export const ORIGIN_LABEL: Record<Origin, string> = {
  ledger: "From the panel's decision",
  report: 'From the reviewer report',
  human: 'From you',
}

/** A machine-answered field the person answered instead (rule 9). */
export function isOverride(field: FormField): boolean {
  return field.source !== 'human' && field.origin === 'human'
}

/** Why the download is not possible yet, in plain words; empty when it is. */
export function blockers(preview: FormPreview | null, submission: string | null): string[] {
  if (!preview) return ['Choose the offline review file first.']
  const out: string[] = []
  if (!submission) out.push('Pick the submission this review fills.')
  const names = preview.fields.filter((f) => preview.missing.includes(f.fieldId)).map((f) => f.question)
  if (names.length) out.push(`Answer the required ${names.length === 1 ? 'question' : 'questions'}: ${names.join(', ')}.`)
  return out
}

/** Field ids a 422 names as `answers.<field_id>: required answer missing`. */
export function missingFromErrors(errors: readonly string[]): string[] {
  return errors.map((e) => /^answers\.([^:]+):/.exec(e)?.[1]).filter((x): x is string => !!x)
}

const KEY = (programId: string) => `protoneo.review.form.${programId}`

export function rememberForm(programId: string, name: string, text: string): void {
  try {
    sessionStorage.setItem(KEY(programId), JSON.stringify({ name, text }))
  } catch {
    // Storage full or blocked: the reviewer picks the file again next time.
  }
}

export function lastForm(programId: string): { name: string; text: string } | null {
  try {
    const raw = sessionStorage.getItem(KEY(programId))
    const o = raw ? obj(JSON.parse(raw)) : {}
    return typeof o.name === 'string' && typeof o.text === 'string' && o.text ? { name: o.name, text: o.text } : null
  } catch {
    return null
  }
}
