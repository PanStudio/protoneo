import { describe, expect, it } from 'vitest'
import { askable, deskLeads } from './askLeads'
import type { ClaimsMap, MapClaim } from './claimsMap'
import type { DeskCrux } from './layers'

const crux = (id: string, spans: number, settle?: string): DeskCrux => ({
  id, text: `The panel split over ${id}.`, criterionId: null, events: [], spanIds: Array.from({ length: spans }, (_, i) => `${id}:${i}`), settle,
} as DeskCrux)
const claim = (label: string, support: MapClaim['support'], missing: string[] = []): MapClaim => ({
  nodeId: label, type: 'claim', label, detail: '', spanId: `at:${label}`, quote: 'q', page: 4, section: null, held: true,
  backing: [], shown: [], claims: 0, limits: [], missing, echo: null, said: [], cruxes: [], support, why: '',
})
const map = (claims: MapClaim[]): ClaimsMap => ({ contributions: [], claims, counts: { held: 0, thin: 0, open: 0 }, caveats: [] })

describe('desk ask leads', () => {
  it('puts what would settle a split to the paper, and passes over what only reports the panel', () => {
    expect(askable('Check whether 41.0 and 41.8 match; Report both.')).toBe('Check whether 41.0 and 41.8 match.')
    expect(askable('Authors should state the node count. More.')).toBe('State the node count.')
    expect(askable('Controlled host baselines would show the scope of work.')).toBe('Does the paper report controlled host baselines?')
    expect(askable('Panelist B identifies variance as grounds for a higher rating.')).toBeNull()
  })

  it('asks what would settle the best-anchored splits, on their passages', () => {
    const leads = deskLeads({
      map: null,
      cruxes: [crux('a', 1, 'Measure it.'), crux('b', 3, 'Run three seeds; Report the spread.'), crux('c', 0, 'Run it.'), crux('d', 5), crux('e', 2, 'Verify the score.')],
      pageOf: (id) => (id === 'b:0' ? 7 : null),
    })
    expect(leads.map((l) => l.title)).toEqual(['Run three seeds.', 'Verify the score.'])
    expect(leads[0]!.question).toContain("The panel's dispute: The panel split over b.")
    expect(leads[0]!.why).toBe('Would settle a split in the panel · p. 7')
    expect(leads[0]!.about?.spanIds).toEqual(['b:0', 'b:1', 'b:2'])
  })

  it('asks a split a panelist asked about first, in the question\'s words, and once', () => {
    const asked = (id: string, spans: number, question: string): DeskCrux => ({ ...crux(id, spans, 'Verify and correct the score.'), asked: question })
    const leads = deskLeads({
      map: null,
      cruxes: [crux('a', 9, 'Measure it.'), asked('b', 1, 'Which score is right?'), asked('c', 2, 'Which score is right?'), asked('d', 0, 'Unanchored?')],
      pageOf: (id) => (id === 'c:0' ? 3 : null),
    })
    expect(leads.map((l) => l.title)).toEqual(['Which score is right?', 'Measure it.'])
    expect(leads[0]!.why).toBe('A panelist’s question in a split · p. 3')
    expect(leads[0]!.question).toContain("The panel's dispute: The panel split over c.")
  })

  it('asks after unsupported claims before thin ones, and after a number nothing holds', () => {
    const leads = deskLeads({
      map: map([claim('Fast', 'held'), claim('Thin one', 'thin'), claim('Bold', 'open', ['41.8 BLEU'])]),
      cruxes: [],
      pageOf: () => null,
    })
    expect(leads.map((l) => l.title)).toEqual(['Where does 41.8 BLEU in “Bold” come from?', 'What backs “Thin one”?'])
    expect(leads[1]!.why).toBe('Thin in the claims map · p. 4')
    expect(leads[1]!.about).toEqual({ spanIds: ['at:Thin one'], quote: 'q', page: 4 })
  })

  it('asks after the measured number a claim leaves bare, not the round setting it names', () => {
    const leads = deskLeads({ map: map([claim('Bounded', 'open', ['500 ms', '62%', '5 s'])]), cruxes: [], pageOf: () => null })
    expect(leads[0]!.title).toBe('Where does 62% in “Bounded” come from?')
  })
})
