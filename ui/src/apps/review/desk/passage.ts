// Everything known about one passage, as plain data for the passage panel.
import type { Criterion, LedgerCitation, LedgerEntry, LedgerSnapshot } from '../../../kernel/run/adapters'
import type { CheckResult, ComplianceResult, Finding } from '../intake/submissions'
import { isPassageEvent, spanCitations, type AnalysisNode, type DeskCrux, type PaperAnalysis } from './layers'

export interface Citing {
  event: LedgerEntry
  citation: LedgerCitation
}

export interface Camp {
  participantId: string
  value: number | string | boolean | null
  min: number
  max: number
}

export interface PassageCrux extends DeskCrux {
  camps: Camp[]
}

export interface Neighbor {
  relation: string
  node: AnalysisNode
}

export interface PassageFinding {
  check: CheckResult['check']
  finding: Finding
}

export interface PassageFacts {
  citing: Citing[]
  cruxes: PassageCrux[]
  nodes: AnalysisNode[]
  findings: PassageFinding[]
}

export interface FactInputs {
  sourceId: string
  ledger: readonly LedgerEntry[]
  cruxes: readonly DeskCrux[]
  snapshot: LedgerSnapshot | null
  criteria: readonly Criterion[]
  analysis: PaperAnalysis | null
  compliance: ComplianceResult | null
}

export function cruxCamps(criterionId: string | null, input: FactInputs): Camp[] {
  const criterion = input.criteria.find((c) => c.criterionId === criterionId)
  if (!criterion) return []
  const levels = criterion.scale.labels.length || criterion.scale.options.length
  const min = criterion.scale.min ?? 1
  const max = criterion.scale.max ?? (levels || 5)
  // Lowest first, so the split reads along the row.
  return Object.entries(input.snapshot?.stances ?? {})
    .flatMap(([participantId, row]) => {
      const value = row[criterion.criterionId]?.value
      return typeof value === 'number' || typeof value === 'string' || typeof value === 'boolean' ? [{ participantId, value, min, max }] : []
    })
    .sort((a, b) => Number(a.value) - Number(b.value) || a.participantId.localeCompare(b.participantId))
}

export function passageFacts(spanIds: readonly string[], input: FactInputs): PassageFacts {
  const here = new Set(spanIds)
  const touches = (ids: readonly string[]) => ids.some((id) => here.has(id))
  return {
    citing: input.ledger.filter(isPassageEvent).flatMap((event) =>
      spanCitations(event, input.sourceId).filter((c) => here.has(c.spanId)).map((citation) => ({ event, citation })),
    ),
    cruxes: input.cruxes.filter((c) => touches(c.spanIds)).map((c) => ({ ...c, camps: cruxCamps(c.criterionId, input) })),
    nodes: (input.analysis?.nodes ?? []).filter((n) => touches(n.citations.map((c) => c.span_id))),
    findings: (input.compliance?.checks ?? []).flatMap((check) =>
      check.findings.filter((f) => f.span_id && here.has(f.span_id)).map((finding) => ({ check: check.check, finding })),
    ),
  }
}

const RELATIONS: Record<string, [string, string]> = {
  supports: ['Supports', 'Supported by'],
  evaluated_on: ['Evaluated on', 'Evaluates'],
  measured_by: ['Measured by', 'Measures'],
  compared_to: ['Compared to', 'Compared to'],
  produces: ['Produces', 'Produced by'],
  limits: ['Limits', 'Limited by'],
  assumes: ['Assumes', 'Assumed by'],
}

/** A node's neighbors by edge, in either direction, worded from this node's side. */
export function neighbors(node: AnalysisNode, analysis: PaperAnalysis | null): Neighbor[] {
  const byId = new Map((analysis?.nodes ?? []).map((n) => [n.node_id, n]))
  return (analysis?.edges ?? []).flatMap((edge): Neighbor[] => {
    const words = RELATIONS[edge.type] ?? [edge.type, edge.type]
    const other = edge.source === node.node_id ? byId.get(edge.target) : edge.target === node.node_id ? byId.get(edge.source) : undefined
    return other ? [{ relation: edge.source === node.node_id ? words[0] : words[1], node: other }] : []
  })
}
