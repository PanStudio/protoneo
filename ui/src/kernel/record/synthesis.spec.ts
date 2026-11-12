import { describe, expect, it } from 'vitest'
import { readSynthesis, refLabel } from './synthesis'

describe('synthesis note', () => {
  it('reads agreements, splits and the plan, skipping empty items', () => {
    const s = readSynthesis({
      synthesis: {
        agreements: [{ text: ' Clear motivation. ', events: ['e3', 'e30'] }, { text: '' }],
        cruxes: [{ text: 'Is it novel?', events: ['e9'], status: 'unresolved' }],
        revision_plan: [{ action: 'Run a matched campaign.', events: [], priority: 'high' }],
      },
    })
    expect(s?.agreements).toEqual([{ text: 'Clear motivation.', events: ['e3', 'e30'], tag: null }])
    expect(s?.splits[0]?.tag).toBe('unresolved')
    expect(s?.plan[0]).toMatchObject({ text: 'Run a matched campaign.', tag: 'high' })
  })

  it('is null without a structured note, and labels event lists compactly', () => {
    expect(readSynthesis({ synthesis: { agreements: [] } })).toBeNull()
    expect(readSynthesis(undefined)).toBeNull()
    expect([refLabel(['e3']), refLabel(['e3', 'e4', 'e9'])]).toEqual(['e3', 'e3 +2'])
  })
})
