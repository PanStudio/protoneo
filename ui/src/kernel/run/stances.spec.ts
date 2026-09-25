import { describe, expect, it } from 'vitest'
import { criteriaFromSpec, participantsFromSpec, toLedgerEntry } from './adapters'
import { axisFor, stanceChanges, stanceTrajectories } from './stances'

const spec = {
  criteria: [
    { criterion_id: 'soundness', title: 'Soundness', scale: { kind: 'numeric', min: 1, max: 5, step: 1 } },
    { criterion_id: 'verdict', title: 'Verdict', scale: { kind: 'ordinal', labels: ['reject', 'weak', 'accept'] } },
    { criterion_id: 'track', title: 'Track', scale: { kind: 'categorical', options: ['systems', 'theory'] } },
    { criterion_id: 'ok', title: 'Complies', scale: { kind: 'boolean' } },
    { criterion_id: 'notes', title: 'Notes', scale: { kind: 'text' } },
  ],
  participants: [
    { participant_id: 'p_b', role: 'skeptic', kind: 'ai' },
    { participant_id: 'p_a', role: 'technical', kind: 'ai' },
  ],
}

const stance = (seq: number, speaker: string, criterion_id: string, value: unknown) =>
  toLedgerEntry({ event_id: `e${seq}`, seq, speaker, kind: 'stance', criterion_id, value, confidence: 0.5 })

describe('stance trajectories', () => {
  const criteria = criteriaFromSpec(spec)
  const participants = participantsFromSpec(spec)
  const ledger = [
    stance(7, 'p_a', 'soundness', 2),
    stance(3, 'p_a', 'soundness', 4),
    stance(4, 'p_b', 'soundness', 3),
    stance(5, 'p_a', 'verdict', 'accept'),
    stance(6, 'p_a', 'verdict', 'maybe'),
    stance(8, 'p_b', 'track', 'theory'),
    stance(9, 'p_b', 'ok', true),
    stance(10, 'p_b', 'notes', 'free text'),
    stance(11, 'p_a', 'soundness', 9),
    toLedgerEntry({ event_id: 'e12', seq: 12, speaker: 'p_a', kind: 'claim', text: 'not a stance' }),
  ]
  const result = stanceTrajectories(criteria, participants, ledger)
  const byId = Object.fromEntries(result.map((t) => [t.criterion.criterionId, t]))

  it('builds one series per participant in spec order with points sorted by seq', () => {
    const soundness = byId.soundness!
    expect(soundness.series.map((s) => [s.participantId, s.label])).toEqual([
      ['p_b', 'skeptic'],
      ['p_a', 'technical'],
    ])
    expect(soundness.series[1]!.points.map((p) => [p.seq, p.y])).toEqual([
      [3, 4],
      [7, 2],
    ])
    // Out of range values are counted, not plotted.
    expect(soundness.offScale).toBe(1)
    expect(soundness.axis).toEqual({ min: 1, max: 5, ticks: [], ordered: true })
  })

  it('places labelled scales on level indices', () => {
    expect(byId.verdict!.series[0]!.points.map((p) => p.y)).toEqual([2])
    expect(byId.verdict!.offScale).toBe(1)
    expect(byId.verdict!.axis!.ticks.map((t) => t.label)).toEqual(['reject', 'weak', 'accept'])
    expect(byId.track!.series[0]!.points[0]!.y).toBe(1)
    expect(byId.track!.axis!.ordered).toBe(false)
    expect(byId.ok!.series[0]!.points[0]!.y).toBe(1)
  })

  it('gives text criteria no axis', () => {
    expect(byId.notes!.axis).toBeNull()
    expect(byId.notes!.series).toEqual([])
  })

  it('counts stance changes', () => {
    expect(stanceChanges(result)).toBe(1)
  })

  it('labels numeric ordinal levels when labels match the levels', () => {
    const axis = axisFor({ kind: 'ordinal', min: 1, max: 3, step: 1, labels: ['low', 'mid', 'high'], options: [] })
    expect(axis!.ticks).toEqual([
      { y: 1, label: 'low' },
      { y: 2, label: 'mid' },
      { y: 3, label: 'high' },
    ])
  })
})
