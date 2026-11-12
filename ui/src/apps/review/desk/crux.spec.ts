import { describe, expect, it } from 'vitest'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import { cruxView } from './crux'
import type { DeskCrux } from './layers'
import type { FactInputs } from './passage'

function event(eventId: string, kind: string, speaker: string, extra: Partial<LedgerEntry> = {}): LedgerEntry {
  return {
    eventId, seq: Number(eventId.slice(1)), turnId: null, speaker, kind, criterionId: null, targets: [], addressedTo: [],
    text: `${kind} by ${speaker}`, value: null, confidence: null, citations: [], verification: 'verified', tags: [], valid: true, createdAt: null, ...extra,
  }
}

const crux = (extra: Partial<DeskCrux>): DeskCrux => ({ id: 'c1', text: 'Is it novel?', criterionId: null, events: [], spanIds: [], ...extra })

function inputs(ledger: LedgerEntry[], stances: Record<string, number> = {}): FactInputs {
  return {
    sourceId: 'src', ledger, cruxes: [], analysis: null, compliance: null,
    criteria: [{ criterionId: 'nov', title: 'Novelty', scale: { kind: 'ordinal', min: 1, max: 5, step: 1, labels: [], options: [] } }],
    snapshot: { seq: 1, cruxes: [], openItems: {}, stances: Object.fromEntries(Object.entries(stances).map(([p, v]) => [p, { nov: { value: v, confidence: null, eventId: null } }])) },
  }
}

describe('crux card view', () => {
  it('sorts a claim crux into holds and disputes and drops withdrawn events', () => {
    const ledger = [
      event('e1', 'claim', 'a'), event('e2', 'challenge', 'b'), event('e3', 'question', 'c'),
      event('e4', 'correction', 'd', { valid: false }), event('e5', 'support', 'c'),
    ]
    const view = cruxView(crux({ events: ['e1', 'e2', 'e3', 'e4', 'e5'] }), inputs(ledger), null, 'open')
    expect(view.sides).toEqual(['Holds', 'Disputes'])
    expect(view.holds.map((s) => s.eventId)).toEqual(['e1', 'e5'])
    expect(view.disputes.map((s) => s.eventId)).toEqual(['e2'])
    expect(view.spread).toBeNull()
  })

  it('splits a criterion crux by score and reports the spread and median', () => {
    const ledger = [event('e1', 'stance', 'a', { value: 2 }), event('e2', 'stance', 'b', { value: 5 }), event('e3', 'stance', 'c', { value: 4 })]
    const view = cruxView(crux({ criterionId: 'nov', events: ['e1', 'e2', 'e3'] }), inputs(ledger, { a: 2, b: 5, c: 4 }), null, 'left')
    expect(view.sides).toEqual(['Scores higher', 'Scores lower'])
    expect(view.holds.map((s) => s.eventId)).toEqual(['e2', 'e3'])
    expect(view.disputes.map((s) => s.eventId)).toEqual(['e1'])
    expect([view.spread, view.median, view.min, view.max]).toEqual([3, 4, 1, 5])
  })

  it('names the last event as the move only for a settled crux', () => {
    const ledger = [event('e1', 'claim', 'a'), event('e2', 'concession', 'b')]
    expect(cruxView(crux({ events: ['e1', 'e2'] }), inputs(ledger), null, 'settled').movedBy).toBe('e2')
    expect(cruxView(crux({ events: ['e1', 'e2'] }), inputs(ledger), null, 'open').movedBy).toBeNull()
  })
})
