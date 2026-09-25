import { describe, expect, it } from 'vitest'
import type { LedgerEntry } from '../run/adapters'
import { argumentMap } from './map'

const ev = (seq: number, speaker: string, kind: string, targets: string[] = []): LedgerEntry => ({
  eventId: `e${seq}`,
  seq,
  turnId: null,
  speaker,
  kind,
  criterionId: null,
  targets,
  addressedTo: [],
  text: '',
  value: null,
  confidence: null,
  citations: [],
  verification: 'not_applicable',
  tags: [],
  valid: null,
  createdAt: null,
})

describe('argumentMap', () => {
  it('lays events out by lane and sequence and links responses to their targets', () => {
    const map = argumentMap(
      [ev(3, 'p_b', 'challenge', ['e1']), ev(1, 'p_a', 'claim'), ev(4, 'p_a', 'answer', ['e3', 'e99']), ev(2, 'system', 'note')],
      ['p_a', 'p_b'],
      (e) => e.kind !== 'note',
    )
    expect(map.lanes).toEqual(['p_a', 'p_b'])
    expect(map.nodes.map((n) => [n.entry.eventId, n.lane])).toEqual([
      ['e1', 0],
      ['e3', 1],
      ['e4', 0],
    ])
    expect(map.nodes[0]!.x).toBeLessThan(map.nodes[1]!.x)
    // e99 is not shown, so only resolvable targets become links.
    expect(map.links.map((l) => `${l.from.entry.eventId}->${l.to.entry.eventId}`)).toEqual(['e3->e1', 'e4->e3'])
  })
})
