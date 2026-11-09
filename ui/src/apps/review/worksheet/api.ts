// The worksheet API (D-37) and the one place that maps its bodies.
export type Answer = string | boolean
export type WorksheetStatus = 'draft' | 'ready' | 'exported'
export type FieldKind = 'choice' | 'text' | 'confirm'

export interface FieldCitation {
  spanId: string
  quote: string
  status: string
}

export interface Suggestion {
  text: string
  requestedAt: string
  citations: FieldCitation[]
}

export interface WorksheetField {
  fieldId: string
  question: string
  instructions: string
  kind: FieldKind
  required: boolean
  options: string[]
  value: Answer | null
  origin: 'panel' | 'you' | null
  confirmed: boolean
  panelValue: Answer | null
  panelSpread: number | null
  panelLabel: string | null
  citations: FieldCitation[]
  suggestion: Suggestion | null
  revising: boolean
  reviseError: string | null
}

export interface FormBlock {
  submission: string
  title: string | null
}

export interface Worksheet {
  status: WorksheetStatus
  packetKey: string | null
  fields: WorksheetField[]
  missing: string[]
  blocks: FormBlock[]
}

type Json = Record<string, unknown>

const obj = (v: unknown): Json => (typeof v === 'object' && v !== null ? (v as Json) : {})
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const answer = (v: unknown): Answer | null => (typeof v === 'string' || typeof v === 'boolean' ? v : null)

function toCitation(raw: unknown): FieldCitation {
  const c = obj(raw)
  return { spanId: String(c.span_id ?? ''), quote: String(c.quote ?? ''), status: String(c.verification ?? 'not_checked') }
}

function toSuggestion(raw: unknown): Suggestion | null {
  if (!raw) return null
  const s = obj(raw)
  return { text: String(s.text ?? ''), requestedAt: String(s.requested_at ?? ''), citations: list(s.citations).map(toCitation) }
}

export function toWorksheet(body: unknown): Worksheet {
  const o = obj(body)
  return {
    status: (o.status as WorksheetStatus) ?? 'draft',
    packetKey: typeof o.packet_key === 'string' ? o.packet_key : null,
    missing: list(o.missing).map(String),
    blocks: list(o.blocks).map((b) => ({ submission: String(obj(b).submission ?? ''), title: typeof obj(b).title === 'string' ? (obj(b).title as string) : null })),
    fields: list(o.fields).map((raw) => {
      const f = obj(raw)
      return {
        fieldId: String(f.field_id),
        question: String(f.question),
        instructions: String(f.instructions ?? ''),
        kind: f.kind as FieldKind,
        required: f.required === true,
        options: list(f.options).map(String),
        value: answer(f.value),
        origin: (f.origin as 'panel' | 'you' | null) ?? null,
        confirmed: f.confirmed === true,
        panelValue: answer(f.panel_value),
        panelSpread: typeof f.panel_spread === 'number' ? f.panel_spread : null,
        panelLabel: typeof f.panel_label === 'string' ? f.panel_label : null,
        citations: list(f.citations).map(toCitation),
        suggestion: toSuggestion(f.suggestion),
        revising: f.revising === true,
        reviseError: typeof f.revise_error === 'string' ? f.revise_error : null,
      }
    }),
  }
}
