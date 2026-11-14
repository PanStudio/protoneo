// What the desk paints on the paper: six layers of marks built from the ledger,
// the compliance result, the source's objects and the paper analysis (D-32). All
// pure, so a reload rebuilds the same page from the same record.
import type { LedgerCitation, LedgerEntry, LedgerSnapshot } from '../../../kernel/run/adapters'
import type { ObjectEntry } from '../../../kernel/source/adapters'
import { captionBody } from '../../../kernel/source/printed'
import type { MarkShape, SourceLayer, SpanMark } from '../../../kernel/source/layers'
import type { PaperAnalysis } from '../api'
import { checkLabel, type ComplianceResult } from '../intake/submissions'

export type { PaperAnalysis }
export type AnalysisNode = PaperAnalysis['nodes'][number]

export const LAYER_LABELS: Record<string, string> = {
  panel: 'Panel marks',
  checks: 'Quotes not in the paper',
  cruxes: 'Cruxes',
  compliance: 'Compliance findings',
  objects: 'Figures, tables and equations',
  graph: 'Claims and methods',
}

const SHAPES: Partial<Record<string, MarkShape>> = {
  claim: 'claim',
  evidence: 'claim',
  question: 'question',
  challenge: 'challenge',
  correction: 'challenge',
  answer: 'answer',
  concession: 'concession',
  retract: 'concession',
  note: 'note',
  support: 'note',
}

/** An event that speaks about a passage. Stances and decisions have none. */
export function isPassageEvent(event: LedgerEntry): boolean {
  return event.kind in SHAPES
}

/** A quote the kernel checked and could not stand behind. Not checked yet is not a failure. */
export function isFailedQuote(status: string): boolean {
  return status !== 'verified' && status !== 'not_checked'
}

export function spanCitations(event: LedgerEntry, sourceId: string): (LedgerCitation & { spanId: string })[] {
  return event.citations.filter((c): c is LedgerCitation & { spanId: string } => !!c.spanId?.startsWith(`${sourceId}:`))
}

function clip(text: string, n = 100): string {
  return text.length > n ? `${text.slice(0, n - 1)}…` : text
}

export interface DeskCrux {
  id: string
  text: string
  criterionId: string | null
  events: string[]
  /** The spans its events cite, on this source. */
  spanIds: string[]
  /** What would settle it, in the synthesizer's words. */
  settle?: string | null
  /** The latest question a panelist put among its events, in their words. */
  asked?: string | null
  /** Who wrote the text, whose "Panelist A" its letters are; null for the desk's own words. */
  speaker?: string | null
}

interface SynthesisCrux {
  text?: unknown
  events?: unknown
  status?: unknown
  resolution?: unknown
}

function synthesisCruxes(ledger: readonly LedgerEntry[]): { cruxes: SynthesisCrux[]; speaker: string | null } {
  const note = [...ledger].reverse().find((e) => e.kind === 'note' && e.tags.includes('synthesis'))
  const synthesis = note?.ext?.synthesis as { cruxes?: unknown } | undefined
  return { cruxes: Array.isArray(synthesis?.cruxes) ? (synthesis.cruxes as SynthesisCrux[]) : [], speaker: note?.speaker ?? null }
}

// A stance cites nothing itself, so the passage of a stance that answers an event
// is the passage of that event. One hop only: further than that is not this crux.
function cruxSpans(events: readonly string[], byId: ReadonlyMap<string, LedgerEntry>, sourceId: string): string[] {
  const spans = new Set<string>()
  for (const id of events) {
    const event = byId.get(id)
    if (!event || event.valid === false) continue
    const own = spanCitations(event, sourceId)
    const cited = own.length ? own : event.targets.flatMap((t) => (byId.get(t) ? spanCitations(byId.get(t)!, sourceId) : []))
    for (const c of cited) spans.add(c.spanId)
  }
  return [...spans]
}

/** The panel's open disagreements: live cruxes joined with what the latest synthesis left unresolved. */
export function openCruxes(
  ledger: readonly LedgerEntry[],
  snapshot: LedgerSnapshot | null,
  sourceId: string,
  title: (criterionId: string) => string = (id) => id,
): DeskCrux[] {
  const byId = new Map(ledger.map((e) => [e.eventId, e]))
  const out: DeskCrux[] = []
  const byCriterion = new Map<string, DeskCrux>()
  for (const crux of snapshot?.cruxes ?? []) {
    if (crux.kind === 'criterion' && crux.criterionId) {
      const stances = Object.values(snapshot?.stances ?? {}).flatMap((row) => row[crux.criterionId!]?.eventId ?? [])
      const entry = { id: `criterion:${crux.criterionId}`, text: `The panel is split on ${title(crux.criterionId)}.`, criterionId: crux.criterionId, events: stances, spanIds: [] }
      byCriterion.set(crux.criterionId, entry)
      out.push(entry)
    } else if (crux.eventId) {
      const claim = byId.get(crux.eventId)
      out.push({ id: `claim:${crux.eventId}`, text: claim?.text || 'A claim stands challenged.', criterionId: null, events: [crux.eventId, ...crux.openItems], spanIds: [], speaker: claim?.speaker ?? null })
    }
  }
  const synthesis = synthesisCruxes(ledger)
  const open = synthesis.cruxes.flatMap((raw, i) => {
    if (raw.status === 'resolved' || !Array.isArray(raw.events)) return []
    const events = raw.events.map(String)
    const tally = new Map<string, number>()
    for (const id of events) {
      const c = byId.get(id)?.criterionId
      if (c) tally.set(c, (tally.get(c) ?? 0) + 1)
    }
    const [criterionId, weight] = [...tally].reduce<[string | null, number]>((best, [c, n]) => (n > best[1] ? [c, n] : best), [null, 0])
    return [{ raw, i, events, criterionId, weight }]
  })
  // A split on a criterion is one crux. Several synthesis cruxes may cite its
  // stances; the one that cites the most of them speaks for it, and the rest
  // stand on their own rather than overwrite it.
  const claimant = new Map<string, number>()
  for (const c of open) {
    if (c.criterionId && byCriterion.has(c.criterionId) && c.weight > (open[claimant.get(c.criterionId) ?? -1]?.weight ?? 0)) {
      claimant.set(c.criterionId, open.indexOf(c))
    }
  }
  open.forEach(({ raw, i, events, criterionId }, at) => {
    const text = typeof raw.text === 'string' ? raw.text : ''
    const settle = typeof raw.resolution === 'string' && raw.resolution ? raw.resolution : null
    const live = criterionId && claimant.get(criterionId) === at ? byCriterion.get(criterionId) : undefined
    if (live) {
      live.events = [...new Set([...live.events, ...events])]
      if (text) Object.assign(live, { text, speaker: synthesis.speaker })
      live.settle = settle
    } else {
      out.push({ id: `synthesis:${i}`, text, criterionId, events, spanIds: [], settle, speaker: synthesis.speaker })
    }
  })
  const asked = (events: readonly string[]) =>
    events
      .map((id) => byId.get(id))
      .filter((e): e is LedgerEntry => e?.kind === 'question' && e.valid !== false && !!e.text.trim())
      .sort((a, b) => b.seq - a.seq)[0]
      ?.text.trim() ?? null
  return out.map((c) => ({ ...c, spanIds: cruxSpans(c.events, byId, sourceId), asked: asked(c.events) }))
}

/** The cruxes the synthesis records as resolved in debate. */
export function settledCruxes(ledger: readonly LedgerEntry[], sourceId: string): DeskCrux[] {
  const byId = new Map(ledger.map((e) => [e.eventId, e]))
  const { cruxes, speaker } = synthesisCruxes(ledger)
  return cruxes.flatMap((raw, i): DeskCrux[] => {
    if (raw.status !== 'resolved' || !Array.isArray(raw.events)) return []
    const events = raw.events.map(String)
    const text = typeof raw.text === 'string' ? raw.text : ''
    const settle = typeof raw.resolution === 'string' && raw.resolution ? raw.resolution : null
    return [{ id: `settled:${i}`, text, criterionId: null, events, spanIds: cruxSpans(events, byId, sourceId), settle, speaker }]
  })
}

export interface MarkInputs {
  sourceId: string
  ledger: readonly LedgerEntry[]
  who: { short(id: string): string; color(id: string): string } | null
  cruxes: readonly DeskCrux[]
  compliance: ComplianceResult | null
  objects: readonly ObjectEntry[]
  analysis: PaperAnalysis | null
  /** Events that arrived moments ago, in this session. */
  fresh: ReadonlySet<string>
}

function panelMarks(input: MarkInputs): SpanMark[] {
  return input.ledger.filter(isPassageEvent).flatMap((event) =>
    spanCitations(event, input.sourceId).flatMap((c, i): SpanMark[] => {
      const fresh = input.fresh.has(event.eventId)
      // A quote not in the paper stays painted with the checks layer off (rule 6).
      if (isFailedQuote(c.status)) return [unmatched(`panel:${event.eventId}:${i}`, 'panel', c, fresh)]
      const speaker = input.who?.short(event.speaker) ?? event.speaker
      const quote = c.status === 'verified' ? '' : ' The quote is not checked yet.'
      return [{
        id: `panel:${event.eventId}:${i}`,
        spanId: c.spanId,
        layer: 'panel',
        shape: 'tick',
        color: input.who?.color(event.speaker) ?? 'var(--pn-text-muted)',
        hollow: c.status !== 'verified',
        faded: event.valid === false,
        fresh,
        quote: c.quote,
        label: `${speaker}, ${event.kind}: ${clip(event.text)}${quote}`,
      }]
    }),
  )
}

function unmatched(id: string, layer: string, c: LedgerCitation & { spanId: string }, fresh: boolean): SpanMark {
  return { id, spanId: c.spanId, layer, shape: 'square', color: 'var(--pn-warn)', hollow: true, fresh, tint: 'warn', quote: c.quote, label: `Quote not in the paper: ${clip(c.quote)}` }
}

/** Quiet when right: a matched quote has no mark, a quote not in the paper always has one. */
function checkMarks(input: MarkInputs): SpanMark[] {
  return input.ledger.filter(isPassageEvent).flatMap((event) =>
    spanCitations(event, input.sourceId).flatMap((c, i): SpanMark[] =>
      isFailedQuote(c.status) ? [unmatched(`checks:${event.eventId}:${i}`, 'checks', c, input.fresh.has(event.eventId))] : [],
    ),
  )
}

function cruxMarks(input: MarkInputs): SpanMark[] {
  const seen = new Set<string>()
  return input.cruxes.flatMap((crux) =>
    crux.spanIds.flatMap((spanId): SpanMark[] => {
      if (seen.has(spanId)) return []
      seen.add(spanId)
      return [{
        id: `cruxes:${spanId}`,
        spanId,
        layer: 'cruxes',
        shape: 'diamond',
        color: 'var(--pn-signal)',
        fresh: crux.events.some((e) => input.fresh.has(e)),
        tint: 'signal',
        label: `Open crux: ${clip(crux.text)}`,
      }]
    }),
  )
}

function complianceMarks(input: MarkInputs): SpanMark[] {
  return (input.compliance?.checks ?? []).flatMap((check) =>
    check.findings.flatMap((f, i): SpanMark[] => {
      if (!f.span_id || (f.source_id && f.source_id !== input.sourceId)) return []
      const failed = check.status === 'fail'
      return [{
        id: `compliance:${check.check}:${i}`,
        spanId: f.span_id,
        layer: 'compliance',
        shape: 'finding',
        color: failed ? 'var(--pn-warn)' : 'var(--pn-text-muted)',
        tint: failed ? 'warn' : undefined,
        label: `${checkLabel(check.check)}: ${clip(f.note)}`,
      }]
    }),
  )
}

function objectMarks(input: MarkInputs): SpanMark[] {
  return input.objects.flatMap((o): SpanMark[] => {
    const spanId = o.span_id ?? o.caption_span_id
    const caption = captionBody(o)
    if (!spanId) return []
    return [{ id: `objects:${spanId}`, spanId, layer: 'objects', shape: 'object', color: 'var(--pn-text-muted)', label: caption ? `${o.label}: ${clip(caption)}` : o.label }]
  })
}

function graphMarks(input: MarkInputs): SpanMark[] {
  return (input.analysis?.nodes ?? []).flatMap((node) => {
    const spans = [...new Set(node.citations.map((c) => c.span_id))]
    return spans.map((spanId): SpanMark => ({
      id: `graph:${node.node_id}:${spanId}`,
      spanId,
      layer: 'graph',
      shape: 'entity',
      color: 'var(--pn-accent)',
      hollow: !node.verified,
      label: `${node.type}: ${clip(node.label)}${node.verified ? '' : ' Its quote failed the check.'}`,
    }))
  })
}

// The surface paints a span with the first tinted mark it meets and shows the
// first few marks in the gutter, so this order is the priority: what just arrived
// and failed quotes, then disagreement, then findings.
export function buildMarks(input: MarkInputs): SpanMark[] {
  const panel = panelMarks(input)
  return [
    ...panel.filter((m) => m.fresh),
    ...panel.filter((m) => !m.fresh),
    ...checkMarks(input),
    ...cruxMarks(input),
    ...complianceMarks(input),
    ...objectMarks(input),
    ...graphMarks(input),
  ]
}

const PANEL_DEFAULTS = new Set(['panel', 'checks', 'cruxes'])
const INTAKE_DEFAULTS = new Set(['compliance', 'objects'])

/** D-32: the disagreement once a panel has spoken, and what intake found before that. */
export function buildLayers(ids: readonly string[], marks: readonly SpanMark[], panelSpoken: boolean): SourceLayer[] {
  const defaults = panelSpoken ? PANEL_DEFAULTS : INTAKE_DEFAULTS
  return ids.map((id) => ({ id, label: LAYER_LABELS[id] ?? id, on: defaults.has(id), count: marks.filter((m) => m.layer === id).length }))
}
