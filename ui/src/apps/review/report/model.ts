// Reads a report's structured part (numbers bound from the ledger, rule 7)
// into the shapes the report view draws: grid rows, cruxes and evidence.
import type { GridRow } from '../../../kernel/record/grid'
import type { Report } from '../../../kernel/report/adapters'
import { touchesProtected } from '../../../kernel/report/edit'
import type { Criterion, LedgerCitation } from '../../../kernel/run/adapters'
import type { Roster } from '../../../kernel/run/display'

type Json = Record<string, unknown>
const obj = (v: unknown): Json => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Json) : {})
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null)
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)

export interface CruxView {
  criterionId: string | null
  title: string
  spread: number | null
  /** Participant id to value; keys the server sent as role names are resolved. */
  values: Record<string, number | boolean | null>
  eventId: string | null
}

export interface EvidenceItem {
  eventId: string | null
  speaker: string | null
  text: string
  tags: string[]
  criterionId: string | null
  verification: string
  citations: LedgerCitation[]
}

function toCitation(raw: unknown): LedgerCitation {
  const o = obj(raw)
  return { spanId: str(o.span_id), eventId: str(o.event_id), quote: typeof o.quote === 'string' ? o.quote : '', status: str(o.status) ?? 'not_checked' }
}

function byParticipant(raw: unknown, roster: Roster): Record<string, number | boolean | null> {
  const out: Record<string, number | boolean | null> = {}
  for (const [key, v] of Object.entries(obj(raw))) out[roster.resolve(key) ?? key] = typeof v === 'boolean' ? v : num(v)
  return out
}

export function gridRows(report: Report, criteria: readonly Criterion[], roster: Roster, contested: ReadonlySet<string>): GridRow[] {
  const decisions = obj(report.structured.decisions)
  const dists = obj(report.structured.distributions)
  const ids = criteria.length ? criteria.map((c) => c.criterionId) : Object.keys(decisions)
  return ids.map((id) => {
    const c = criteria.find((x) => x.criterionId === id)
    const d = obj(decisions[id])
    const has = Object.keys(d).length > 0
    const value = d.value
    return {
      criterionId: id,
      title: c?.title ?? str(d.title) ?? id,
      min: c?.scale.min ?? 1,
      max: c?.scale.max ?? 5,
      labels: c?.scale.labels ?? [],
      values: byParticipant(dists[id], roster),
      decision: has
        ? {
            value: typeof value === 'number' || typeof value === 'string' || typeof value === 'boolean' ? value : null,
            label: str(d.label),
            method: str(d.method) ?? '',
            eventId: str(d.event_id),
          }
        : null,
      contested: contested.has(id),
      edited: touchesProtected(`decisions.${id}`, report.protectedFields),
    }
  })
}

export function cruxes(report: Report, criteria: readonly Criterion[], roster: Roster): CruxView[] {
  return list(obj(report.structured.lists).cruxes).map((raw) => {
    const o = obj(raw)
    const cid = str(o.criterion_id)
    return {
      criterionId: cid,
      title: criteria.find((c) => c.criterionId === cid)?.title ?? str(o.title) ?? str(o.text) ?? 'Disputed claim',
      spread: num(o.spread),
      values: byParticipant(o.values, roster),
      eventId: str(o.event_id),
    }
  })
}

export function evidence(report: Report, key: 'weaknesses' | 'strengths' | 'questions', roster: Roster): EvidenceItem[] {
  return list(obj(report.structured.lists)[key]).map((raw) => {
    const o = obj(raw)
    const speaker = str(o.speaker)
    return {
      eventId: str(o.event_id),
      speaker: speaker ? (roster.resolve(speaker) ?? speaker) : null,
      text: typeof o.text === 'string' ? o.text : '',
      tags: list(o.tags).map(String),
      criterionId: str(o.criterion_id),
      verification: str(o.verification) ?? 'not_checked',
      citations: list(o.citations).map(toCitation),
    }
  })
}

export interface Metrics {
  citationRate: number | null
  herding: number | null
  changes: number | null
}

export function metrics(report: Report): Metrics {
  const m = obj(report.structured.metrics)
  return { citationRate: num(m.citation_verification_rate), herding: num(m.herding_index), changes: num(m.total_changes) }
}
