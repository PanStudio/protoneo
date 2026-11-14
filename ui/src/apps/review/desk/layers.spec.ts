import { describe, expect, it } from 'vitest'
import type { LedgerCitation, LedgerEntry, LedgerSnapshot } from '../../../kernel/run/adapters'
import { buildLayers, buildMarks, openCruxes, type MarkInputs } from './layers'

const SOURCE = 'src_a'
const span = (n: number) => `${SOURCE}:${String(n).padStart(5, '0')}`

function cite(n: number, status = 'verified'): LedgerCitation {
  return { spanId: span(n), eventId: null, quote: `quote ${n}`, status }
}

function event(eventId: string, kind: string, citations: LedgerCitation[], extra: Partial<LedgerEntry> = {}): LedgerEntry {
  return {
    eventId, seq: Number(eventId.slice(1)), turnId: null, speaker: 'p_a', kind, criterionId: null, targets: [], addressedTo: [],
    text: `${kind} text`, value: null, confidence: null, citations, verification: 'verified', tags: [], valid: true, createdAt: null, ...extra,
  }
}

function inputs(extra: Partial<MarkInputs>): MarkInputs {
  return {
    sourceId: SOURCE, ledger: [], who: { short: () => 'A', color: () => 'var(--pn-series-1)' },
    cruxes: [], compliance: null, objects: [], analysis: null, fresh: new Set(), ...extra,
  }
}

const by = (marks: ReturnType<typeof buildMarks>, layer: string) => marks.filter((m) => m.layer === layer)

describe('desk marks', () => {
  it('draws one panel mark per span citation, shaped by kind, and skips what has no passage', () => {
    const ledger = [
      event('e1', 'claim', [cite(1), cite(2)]),
      event('e2', 'evidence', [cite(3)]),
      event('e3', 'question', [cite(3)]),
      event('e4', 'correction', [cite(4)]),
      event('e5', 'retract', [cite(5)]),
      event('e6', 'support', [cite(6)]),
      event('e7', 'stance', [cite(7)]),
      event('e8', 'decision', [cite(8)]),
      event('e9', 'claim', [{ spanId: 'src_other:00001', eventId: null, quote: 'q', status: 'verified' }]),
      event('e10', 'note', [{ spanId: null, eventId: 'e1', quote: '', status: 'verified' }]),
    ]
    const panel = by(buildMarks(inputs({ ledger })), 'panel')
    expect(panel.map((m) => m.id)).toEqual(['panel:e1:0', 'panel:e1:1', 'panel:e2:0', 'panel:e3:0', 'panel:e4:0', 'panel:e5:0', 'panel:e6:0'])
    expect(new Set(panel.map((m) => m.shape))).toEqual(new Set(['tick']))
    expect(panel[0]!.color).toBe('var(--pn-series-1)')
  })

  it('marks a quote not in the paper on both layers and stays quiet on a matched one (rule 6)', () => {
    const ledger = [event('e1', 'claim', [cite(1, 'unverified'), cite(2), cite(3, 'not_checked')])]
    const marks = buildMarks(inputs({ ledger }))
    const [failed, verified, unchecked] = by(marks, 'panel')
    expect(failed).toMatchObject({ shape: 'square', hollow: true, tint: 'warn' })
    expect(verified).toMatchObject({ shape: 'tick', hollow: false })
    expect(verified!.tint).toBeUndefined()
    expect(unchecked).toMatchObject({ shape: 'tick', hollow: true })
    expect(by(marks, 'checks').map((m) => [m.spanId, m.shape, m.label])).toEqual([[span(1), 'square', failed!.label]])
  })

  it('fades a withdrawn event and flags a fresh one', () => {
    const ledger = [event('e1', 'claim', [cite(1)], { valid: false }), event('e2', 'claim', [cite(2)])]
    // Fresh comes first: a crowded gutter row only shows its first marks.
    const [fresh, gone] = by(buildMarks(inputs({ ledger, fresh: new Set(['e2']) })), 'panel')
    expect(gone).toMatchObject({ faded: true, fresh: false })
    expect(fresh).toMatchObject({ faded: false, fresh: true })
  })

  it('paints a failed quote over a crux on the same span, because the surface takes the first tint', () => {
    const ledger = [event('e1', 'claim', [cite(1, 'unverified')])]
    const marks = buildMarks(inputs({ ledger, cruxes: [{ id: 'c', text: 't', criterionId: null, events: ['e1'], spanIds: [span(1)] }] }))
    expect(marks.find((m) => m.tint)).toMatchObject({ layer: 'panel', tint: 'warn' })
    expect(by(marks, 'cruxes')[0]).toMatchObject({ shape: 'diamond', tint: 'signal', color: 'var(--pn-signal)' })
  })

  it('tints compliance only for a failed check and drops findings with no span', () => {
    const finding = (span_id: string | null) => ({ note: 'n', quote: 'q', page: 1, source_id: SOURCE, span_id })
    const compliance = {
      checks: [
        { check: 'anonymity', status: 'fail', detail: '', findings: [finding(span(1)), finding(null)], omitted: 0 },
        { check: 'references', status: 'pass', detail: '', findings: [finding(span(2))], omitted: 0 },
      ],
    } as unknown as MarkInputs['compliance']
    const marks = by(buildMarks(inputs({ compliance })), 'compliance')
    expect(marks.map((m) => [m.spanId, m.tint, m.shape])).toEqual([[span(1), 'warn', 'finding'], [span(2), undefined, 'finding']])
  })

  it('marks objects untinted and hollows an unverified graph node', () => {
    const objects = [{ kind: 'figure', label: 'Figure 1', span_id: span(1), caption_span_id: null, caption: '' }, { kind: 'table', label: 'T', span_id: null, caption_span_id: span(2), caption: '' }, { kind: 'figure', label: 'x', span_id: null, caption_span_id: null, caption: '' }] as unknown as MarkInputs['objects']
    const node = (node_id: string, verified: boolean, ids: string[]) => ({ node_id, type: 'claim', label: 'L', detail: '', verified, page: 1, section: null, citations: ids.map((span_id) => ({ span_id, quote: 'q', verification: 'verified' })) })
    const analysis = { nodes: [node('n1', true, [span(3), span(3)]), node('n2', false, [span(4)])], edges: [] } as unknown as MarkInputs['analysis']
    const marks = buildMarks(inputs({ objects, analysis }))
    expect(by(marks, 'objects').map((m) => [m.spanId, m.tint])).toEqual([[span(1), undefined], [span(2), undefined]])
    expect(by(marks, 'graph').map((m) => [m.spanId, m.shape, m.hollow])).toEqual([[span(3), 'entity', false], [span(4), 'entity', true]])
  })
})

describe('open cruxes', () => {
  const snapshot = (cruxes: LedgerSnapshot['cruxes'], stances: LedgerSnapshot['stances'] = {}): LedgerSnapshot => ({ seq: 1, stances, cruxes, openItems: {} })
  const claimCrux = { kind: 'claim', criterionId: null, eventId: 'e1', spread: null, extremes: [], openItems: ['e2'] }

  it('reads a claim crux from the snapshot: the claim and its open challenges', () => {
    const ledger = [event('e1', 'claim', [cite(1)]), event('e2', 'challenge', [cite(2)], { targets: ['e1'] })]
    expect(openCruxes(ledger, snapshot([claimCrux]), SOURCE)[0]).toMatchObject({ text: 'claim text', spanIds: [span(1), span(2)] })
  })

  it('joins a criterion crux with the latest synthesis, ignoring resolved ones and older notes', () => {
    const crux = { kind: 'criterion', criterionId: 'merit', eventId: null, spread: 0.5, extremes: [], openItems: [] }
    const stance = (id: string) => ({ value: 1, confidence: null, eventId: id })
    const note = (id: string, cruxes: unknown[]) => event(id, 'note', [], { speaker: 'p_synth', tags: ['synthesis'], ext: { synthesis: { cruxes } } })
    const ledger = [
      event('e1', 'stance', [], { criterionId: 'merit' }),
      event('e2', 'claim', [cite(1)]),
      event('e3', 'claim', [cite(3)]),
      note('e4', [{ text: 'old', events: ['e3'], status: 'unresolved' }]),
      note('e5', [{ text: 'Split on merit.', events: ['e1', 'e2'], status: 'unresolved' }, { text: 'done', events: ['e3'], status: 'resolved' }]),
    ]
    const found = openCruxes(ledger, snapshot([crux], { p_a: { merit: stance('e1') } }), SOURCE)
    expect(found).toHaveLength(1)
    // Its words are the synthesizer's, so its "Panelist A" is read in that seat's view.
    expect(found[0]).toMatchObject({ id: 'criterion:merit', text: 'Split on merit.', spanIds: [span(1)], speaker: 'p_synth' })
  })

  it('lets the synthesis crux citing a split most speak for it, and keeps the others apart', () => {
    const crux = { kind: 'criterion', criterionId: 'merit', eventId: null, spread: 0.5, extremes: [], openItems: [] }
    const ledger = [
      event('e1', 'stance', [], { criterionId: 'merit' }),
      event('e2', 'stance', [], { criterionId: 'merit' }),
      event('e3', 'claim', [cite(1)]),
      event('e4', 'note', [], {
        tags: ['synthesis'],
        ext: { synthesis: { cruxes: [
          { text: 'A side issue.', events: ['e3', 'e1'], status: 'unresolved' },
          { text: 'Merit is split.', events: ['e1', 'e2'], status: 'unresolved' },
        ] } },
      }),
    ]
    const found = openCruxes(ledger, snapshot([crux]), SOURCE)
    expect(found.map((c) => [c.id, c.text])).toEqual([['criterion:merit', 'Merit is split.'], ['synthesis:0', 'A side issue.']])
  })

  it('carries the latest question a panelist put among its events, passing over a withdrawn one', () => {
    const ledger = [
      event('e1', 'claim', [cite(1)]),
      event('e2', 'question', [cite(1)], { text: 'Which score is right?' }),
      event('e3', 'question', [], { text: 'Do both scores share a test set?' }),
      event('e4', 'question', [], { text: 'Withdrawn?', valid: false }),
      event('e5', 'stance', [], { targets: ['e1'] }),
    ]
    const note = event('e6', 'note', [], { tags: ['synthesis'], ext: { synthesis: { cruxes: [
      { text: 'x', events: ['e1', 'e4', 'e3', 'e2'], status: 'unresolved' },
      { text: 'y', events: ['e5'], status: 'unresolved' },
    ] } } })
    expect(openCruxes([...ledger, note], null, SOURCE).map((c) => c.asked)).toEqual(['Do both scores share a test set?', null])
  })

  it('finds a stance its passage through what it targets, one hop only', () => {
    const ledger = [event('e1', 'claim', [cite(1)]), event('e2', 'stance', [], { targets: ['e1'] }), event('e3', 'stance', [], { targets: ['e2'] })]
    const note = event('e4', 'note', [], { tags: ['synthesis'], ext: { synthesis: { cruxes: [{ text: 'x', events: ['e2'], status: 'unresolved' }, { text: 'y', events: ['e3'], status: 'unresolved' }] } } })
    const found = openCruxes([...ledger, note], null, SOURCE)
    expect(found.map((c) => c.spanIds)).toEqual([[span(1)], []])
  })
})

describe('layer defaults', () => {
  const ids = ['panel', 'checks', 'cruxes', 'compliance', 'objects', 'graph']
  it('follows D-32 and counts marks per layer', () => {
    const on = (spoken: boolean) => buildLayers(ids, [], spoken).filter((l) => l.on).map((l) => l.id)
    expect(on(true)).toEqual(['panel', 'checks', 'cruxes'])
    expect(on(false)).toEqual(['compliance', 'objects'])
    const marks = buildMarks(inputs({ ledger: [event('e1', 'claim', [cite(1), cite(2)])] }))
    expect(buildLayers(ids, marks, true).map((l) => l.count)).toEqual([2, 0, 0, 0, 0, 0])
  })
})
