// The worksheet API (D-37) and the one place that maps its bodies.
export type Answer = string | boolean
export type WorksheetStatus = 'draft' | 'ready' | 'exported'
export type FieldKind = 'choice' | 'text' | 'confirm'

export interface FieldCitation {
  spanId: string
  /** The panel's event the passage came through, when the writer cited one. */
  eventId: string | null
  quote: string
  status: string
}

export interface Suggestion {
  text: string
  requestedAt: string
  citations: FieldCitation[]
  /** The field's text changed after it was sent back: adopting it would drop that change. */
  stale: boolean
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
  /** Hash of the panel draft shown, sent back when you accept it. */
  draftSha: string | null
  /** The rubric criterion a rating asks for. */
  criterionId: string | null
  /** On a rating, each seat's stance as one of the form's options. */
  seats: Record<string, Answer>
}

/** A criterion crux sides higher or lower; a disputed claim holds or falls. */
export type Side = 'higher' | 'lower' | 'holds' | 'falls' | 'neither'

export interface Ruling {
  side: Side
  note: string
  at: string
}

export interface Approval {
  at: string
  /** False once an answer or ruling changed after you approved. */
  current: boolean
  counts: Record<string, number>
}

export type VerifyKind = 'audit' | 'quote' | 'numbers' | 'external' | 'artifact' | 'proof'

/** One thing the panel could not check, for you to check in the paper. */
export interface VerifyItem {
  itemId: string
  kind: VerifyKind
  title: string
  detail: string
  spanId: string | null
  eventId: string | null
  fieldIds: string[]
}

/** The last venue file written, and whether the answers still read as it says. */
export interface ExportState {
  at: string
  snapshot: string
  current: boolean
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
  rulings: Record<string, Ruling>
  checked: string[]
  approval: Approval | null
  export: ExportState | null
  /** The cruxes the panel left open: `criterion:<id>` or `claim:<event id>`. */
  cruxes: string[]
}

type Json = Record<string, unknown>

const obj = (v: unknown): Json => (typeof v === 'object' && v !== null ? (v as Json) : {})
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const answer = (v: unknown): Answer | null => (typeof v === 'string' || typeof v === 'boolean' ? v : null)
const strOrNull = (v: unknown): string | null => (typeof v === 'string' && v ? v : null)
const SIDES: readonly Side[] = ['higher', 'lower', 'holds', 'falls', 'neither']

function toRulings(raw: unknown): Record<string, Ruling> {
  const out: Record<string, Ruling> = {}
  for (const [id, r] of Object.entries(obj(raw))) {
    const o = obj(r)
    if (SIDES.includes(o.side as Side)) out[id] = { side: o.side as Side, note: String(o.note ?? ''), at: String(o.at ?? '') }
  }
  return out
}

function toApproval(raw: unknown): Approval | null {
  if (!raw) return null
  const o = obj(raw)
  const counts = Object.fromEntries(Object.entries(obj(o.counts)).map(([k, v]) => [k, typeof v === 'number' ? v : 0]))
  return { at: String(o.at ?? ''), current: o.current === true, counts }
}

export function toVerifyItem(raw: unknown): VerifyItem {
  const o = obj(raw)
  return {
    itemId: String(o.item_id ?? ''),
    kind: o.kind as VerifyKind,
    title: String(o.title ?? ''),
    detail: String(o.detail ?? ''),
    spanId: strOrNull(o.span_id),
    eventId: strOrNull(o.event_id),
    fieldIds: list(o.field_ids).map(String),
  }
}

function toCitation(raw: unknown): FieldCitation {
  const c = obj(raw)
  return { spanId: String(c.span_id ?? ''), eventId: strOrNull(c.event_id), quote: String(c.quote ?? ''), status: String(c.verification ?? 'not_checked') }
}

function toSuggestion(raw: unknown): Suggestion | null {
  if (!raw) return null
  const s = obj(raw)
  return { text: String(s.text ?? ''), requestedAt: String(s.requested_at ?? ''), citations: list(s.citations).map(toCitation), stale: s.stale === true }
}

function toExport(raw: unknown): ExportState | null {
  if (!raw) return null
  const o = obj(raw)
  return { at: String(o.at ?? ''), snapshot: String(o.snapshot ?? ''), current: o.current === true }
}

export function toWorksheet(body: unknown): Worksheet {
  const o = obj(body)
  return {
    status: (o.status as WorksheetStatus) ?? 'draft',
    packetKey: typeof o.packet_key === 'string' ? o.packet_key : null,
    missing: list(o.missing).map(String),
    blocks: list(o.blocks).map((b) => ({ submission: String(obj(b).submission ?? ''), title: typeof obj(b).title === 'string' ? (obj(b).title as string) : null })),
    rulings: toRulings(o.rulings),
    checked: list(o.checked).map(String),
    approval: toApproval(o.approval),
    export: toExport(o.export),
    cruxes: list(o.cruxes).map(String),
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
        draftSha: strOrNull(f.draft_sha),
        criterionId: strOrNull(f.criterion_id),
        seats: Object.fromEntries(Object.entries(obj(f.seats)).flatMap(([k, v]) => (answer(v) === null ? [] : [[k, answer(v)!]]))),
      }
    }),
  }
}
