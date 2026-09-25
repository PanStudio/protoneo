// Report shapes (architecture section 10.2) and the one place that maps
// server bodies onto them. Numbers in `structured` come from the ledger;
// sections carry the writer's prose and its citations.
import type { LedgerCitation } from '../run/adapters'

export interface ReportSection {
  sectionId: string
  title: string
  bodyMd: string
  citations: LedgerCitation[]
  verification: string
  status: string
  error: string | null
}

export interface Report {
  reportId: string
  runId: string
  templateId: string
  revision: number
  status: string
  sections: ReportSection[]
  structured: Record<string, unknown>
  protectedFields: string[]
  body: string
  editedBy: string | null
  createdAt: string | null
}

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

function str(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

function toCitation(raw: unknown): LedgerCitation {
  const o = obj(raw)
  return {
    spanId: typeof o.span_id === 'string' ? o.span_id : null,
    eventId: typeof o.event_id === 'string' ? o.event_id : null,
    quote: str(o.quote),
    status: str(o.status, 'not_checked'),
  }
}

export function toReport(body: unknown): Report {
  const o = obj(body)
  return {
    reportId: str(o.report_id) || str(o.id),
    runId: str(o.run_id),
    templateId: str(o.template_id),
    revision: typeof o.revision === 'number' ? o.revision : 0,
    status: str(o.status, 'building'),
    sections: list(o.sections).map((raw) => {
      const s = obj(raw)
      return {
        sectionId: str(s.section_id),
        title: str(s.title, str(s.section_id)),
        bodyMd: str(s.body_md),
        citations: list(s.citations).map(toCitation),
        verification: str(s.verification, 'not_applicable'),
        status: str(s.status, 'done'),
        error: typeof s.error === 'string' ? s.error : null,
      }
    }),
    structured: obj(o.structured),
    protectedFields: list(o.protected_fields).map(String),
    body: str(o.body),
    editedBy: typeof o.edited_by === 'string' ? o.edited_by : null,
    createdAt: typeof o.created_at === 'string' ? o.created_at : null,
  }
}
