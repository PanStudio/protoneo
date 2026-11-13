import { describe, expect, it } from 'vitest'
import type { Stage, StageState } from '../../../kernel/ui/PStageRail.vue'
import { deskMove, routeLegs } from './route'

const IDS = ['intake', 'read', 'analysis', 'panel', 'debate', 'synthesis', 'agenda', 'review', 'export']
function stages(over: Record<string, [StageState, string?]> = {}): Stage[] {
  return IDS.map((id) => ({ id, label: id, owner: 'machine', state: over[id]?.[0] ?? 'done', detail: over[id]?.[1] ?? null }))
}

describe('routeLegs', () => {
  it('names a waiting leg by its stop and sets the record beside the path', () => {
    const legs = routeLegs(stages({ agenda: ['waiting', 'Agenda 2 of 2 · waiting for you'], review: ['queued'], export: ['queued'] }), 'review', 1)
    expect(legs.map((l) => l.id)).toEqual(['paper', 'panel', 'agenda', 'review', 'record'])
    expect(legs[2]).toMatchObject({ state: 'waiting', detail: 'Agenda 2 of 2 · waiting for you' })
    expect(legs[3]).toMatchObject({ state: 'queued', detail: 'Not yet' })
    expect(legs[4]).toMatchObject({ state: 'aside', detail: '1 event' })
  })

  it('says how far a partly walked leg is rather than calling it at work', () => {
    const legs = routeLegs(stages({ synthesis: ['queued'] }), 'report', 0)
    expect(legs[1]).toMatchObject({ state: 'queued', detail: '2 of 3 done' })
    expect(legs.at(-1)!.detail).toBe('The log')
  })
})

describe('deskMove', () => {
  const waiting = stages({ review: ['waiting'], export: ['queued'] })
  const next = { label: 'Confirm 10 answers', tab: 'review' }

  it('names the place its button opens and counts the step', () => {
    const move = deskMove({ stages: waiting, next, tab: 'paper', live: false, stopped: null })
    expect(move).toMatchObject({ state: 'waiting', step: 'Step 8 of 9', title: 'Confirm 10 answers', go: { id: 'review', label: 'Open your review' } })
  })

  it('has no button when its place is open', () => {
    expect(deskMove({ stages: waiting, next, tab: 'review', live: false, stopped: null })).toMatchObject({ go: null, why: 'It is on this page.' })
  })

  it('sends a stopped run to the record and a working one to the panel', () => {
    expect(deskMove({ stages: stages(), next: null, tab: 'paper', live: false, stopped: 'Out of budget' })).toMatchObject({ state: 'blocked', why: 'Out of budget', go: { id: 'record' } })
    const live = deskMove({ stages: stages({ debate: ['running', 'Round 2'] }), next: null, tab: 'paper', live: true, stopped: null })
    expect(live).toMatchObject({ state: 'working', title: 'debate · Round 2', go: { id: 'panel', label: 'Watch the panel' } })
  })
})
