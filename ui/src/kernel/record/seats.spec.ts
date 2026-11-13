import { describe, expect, it } from 'vitest'
import { seatParts } from './seats'

// The synthesizer's own view of the panel: its letters, not anyone else's.
const SYNTH: Record<string, string> = { 'Panelist A': 'p_skeptic', 'Panelist B': 'p_methodology', 'Panelist D': 'p_technical', 'Panelist E': 'p_novelty' }
const resolve = (label: string) => SYNTH[label] ?? null

describe('seatParts', () => {
  it('names each letter of a list as its seat and keeps the words between', () => {
    expect(seatParts('Panelists A, D, and E rate it 2, while Panelist B rates it 3.', resolve)).toEqual([
      { t: 'seat', pid: 'p_skeptic', label: 'Panelist A' },
      { t: 'text', text: ', ' },
      { t: 'seat', pid: 'p_technical', label: 'Panelist D' },
      { t: 'text', text: ', and ' },
      { t: 'seat', pid: 'p_novelty', label: 'Panelist E' },
      { t: 'text', text: ' rate it 2, while ' },
      { t: 'seat', pid: 'p_methodology', label: 'Panelist B' },
      { t: 'text', text: ' rates it 3.' },
    ])
  })

  it('keeps a possessive and a singular mention to one letter', () => {
    expect(seatParts("Panelist D's answer, and Panelist A and I agree", resolve)).toEqual([
      { t: 'seat', pid: 'p_technical', label: 'Panelist D' },
      { t: 'text', text: "'s answer, and " },
      { t: 'seat', pid: 'p_skeptic', label: 'Panelist A' },
      { t: 'text', text: ' and I agree' },
    ])
  })

  it('leaves a mention as written when any of its letters is unknown', () => {
    expect(seatParts('Panelists A and C differ; Panelist C too.', resolve)).toEqual([{ t: 'text', text: 'Panelists A and C differ; Panelist C too.' }])
    expect(seatParts('Panelist A', () => null)).toEqual([{ t: 'text', text: 'Panelist A' }])
  })
})
