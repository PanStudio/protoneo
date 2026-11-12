import { describe, expect, it } from 'vitest'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { TimelineStep } from '../../../kernel/run/feed'
import { recordBands, topEvents } from './record'

const event = (seq: number, kind: string, turnId: string | null, status = 'verified'): LedgerEntry => ({
  eventId: `e${seq}`, seq, turnId, speaker: 'p', kind, criterionId: null, targets: [], addressedTo: [], text: '', value: null, confidence: null,
  citations: [{ spanId: 's:1', eventId: null, quote: 'q', status }], verification: 'verified', tags: [], valid: true, createdAt: null,
})

function step(stepIndex: number, phase: string, turns: [string, string | null, number, number][]): TimelineStep {
  return {
    stepIndex, protocolPath: '', asOfSeq: null, turnIds: turns.map((t) => t[0]), status: 'completed',
    turns: turns.map(([turnId, model, tokens, latency]) => ({
      turnId, stepIndex, participantId: 'p', kind: 'respond', phase, round: 0, status: 'accepted', attempts: 1,
      modelRequested: model, modelServed: model, latencyMs: latency, usage: { total_tokens: tokens }, error: null, violations: [], startedSeq: null,
    })),
  }
}

describe('record lifecycle', () => {
  it('bands turns by stage, with parallel turns costing the longest one, and files system events where the record was', () => {
    const steps = [step(0, 'independent', [['t1', 'm/a', 100, 4000], ['t2', 'm/a', 50, 9000]]), step(1, 'gate', [['t3', null, 0, 0]]), step(2, 'moderated debate', [['t4', 'm/b', 30, 2000]])]
    const ledger = [event(1, 'claim', 't1'), event(2, 'claim', 't2'), event(3, 'note', 't3'), event(4, 'challenge', 't4'), event(5, 'decision', null)]
    const bands = recordBands(steps, ledger)
    expect(bands.map((b) => [b.id, b.owner, b.events.map((e) => e.seq)])).toEqual([
      ['panel', 'machine', [1, 2]], ['agenda', 'human', [3]], ['debate', 'machine', [4, 5]],
    ])
    expect(bands[0]).toMatchObject({ tokens: 150, seconds: 9, models: [{ name: 'm/a', turns: 2 }] })
  })

  it('keeps the three weightiest events in ledger order, a failed quote counting for more', () => {
    const top = topEvents([event(1, 'claim', null), event(2, 'stance', null), event(3, 'decision', null), event(4, 'claim', null, 'unverified'), event(5, 'support', null)])
    expect(top.map((e) => e.seq)).toEqual([1, 3, 4])
  })
})
