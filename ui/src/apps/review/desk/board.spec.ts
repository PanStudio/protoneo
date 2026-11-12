import { describe, expect, it } from 'vitest'
import type { LedgerCitation, LedgerEntry, Participant, TurnRow } from '../../../kernel/run/adapters'
import { boardSeats, criterionStrips, seatRows } from './board'

const seat = (participantId: string, model: string | null = null): Participant => ({ participantId, role: participantId.toUpperCase(), kind: 'model', model, capabilities: ['respond'] })
const turn = (participantId: string, modelServed: string | null, tokens: number): TurnRow => ({
  turnId: `${participantId}${tokens}`, stepIndex: 0, participantId, kind: 'respond', phase: 'independent', round: 0, status: 'accepted', attempts: 1,
  modelRequested: modelServed, modelServed, latencyMs: 10, usage: { total_tokens: tokens }, error: null, violations: [],
})
const cite = (n: number, status: string): LedgerCitation => ({ spanId: `s:${n}`, eventId: null, quote: `q${n}`, status })
const event = (eventId: string, speaker: string, citations: LedgerCitation[], valid = true): LedgerEntry => ({
  eventId, seq: Number(eventId.slice(1)), turnId: null, speaker, kind: 'claim', criterionId: null, targets: [], addressedTo: [],
  text: '', value: null, confidence: null, citations, verification: 'verified', tags: [], valid, createdAt: null,
})

describe('panel board', () => {
  it('gives each seat its served model, turns, tokens and its unmatched quotes first', () => {
    const turns = [turn('a', 'm/x', 100), turn('a', 'm/x', 50), turn('a', 'm/y', 5), turn('b', null, 7)]
    const ledger = [event('e1', 'a', [cite(1, 'verified'), cite(2, 'unverified')]), event('e2', 'a', [cite(3, 'unverified')], false)]
    const [a, b] = seatRows([seat('a'), seat('b', 'm/requested')], turns, ledger)
    expect(a).toMatchObject({ model: 'm/x', turns: 3, tokens: 155 })
    expect(a!.quotes).toMatchObject({ matched: 1, total: 2, unmatched: 1 })
    expect(a!.cites.map((c) => c.citation.spanId)).toEqual(['s:2', 's:1'])
    expect(b).toMatchObject({ model: 'm/requested', turns: 1, tokens: 7, cites: [] })
  })

  it('raises a matched quote whose claim states numbers the quote lacks', () => {
    const plain = event('e1', 'a', [cite(1, 'verified')])
    const counted = { ...event('e2', 'a', [cite(2, 'verified')]), ext: { unsupported_numbers: ['42%'] } }
    const [a] = seatRows([seat('a')], [], [plain, counted])
    expect(a!.cites.map((c) => [c.citation.spanId, c.numbers])).toEqual([['s:2', ['42%']], ['s:1', []]])
  })

  it('seats every panelist that assesses or debates, even in a run without a debate', () => {
    const p = (participantId: string, kind: string, capabilities: string[]): Participant => ({ participantId, role: participantId, kind, model: null, capabilities })
    const seats = boardSeats([p('a', 'ai', ['assess']), p('b', 'model', ['respond']), p('s', 'ai', ['synthesize']), p('h', 'human', ['respond'])])
    expect(seats.map((s) => s.participantId)).toEqual(['a', 'b'])
  })

  it('puts every seat on each scored criterion with median and spread, skipping unscored ones', () => {
    const scale = { kind: 'ordinal' as const, min: 1, max: 5, step: 1, labels: [], options: [] }
    const criteria = [{ criterionId: 'n', title: 'Novelty', scale }, { criterionId: 'c', title: 'Clarity', scale }]
    const snapshot = { seq: 1, cruxes: [], openItems: {}, stances: { a: { n: { value: 2, confidence: null, eventId: null } }, b: { n: { value: 5, confidence: null, eventId: null } } } }
    const who = { label: (id: string) => id, short: (id: string) => id.toUpperCase(), color: () => '', resolve: () => null, human: () => false, ids: ['a', 'b'] }
    const strips = criterionStrips(criteria, snapshot, who)
    expect(strips).toHaveLength(1)
    expect(strips[0]).toMatchObject({ title: 'Novelty', median: 3.5, spread: 3, values: [{ who: 'A', value: 2, series: 0 }, { who: 'B', value: 5, series: 1 }] })
  })
})
