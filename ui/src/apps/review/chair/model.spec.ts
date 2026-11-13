import { describe, expect, it } from 'vitest'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import { chairOpenItems, clipQuote, phaseRail, questionsForChair, scoringSeats } from './model'

const PHASES = ['independent', 'human_gate', 'moderated_debate', 'human_gate', 'synthesize']
const PATHS = PHASES.map((name, i) => `sequence/${i}:${name}`)

function step(stepIndex: number, phase: number, status = 'accepted') {
  return { stepIndex, protocolPath: PATHS[phase]!, turns: [{ status }] } as never
}

const states = (steps: never[], status: string, report: 'none' | 'done' = 'none') => phaseRail(PHASES, steps, status, report).map((s) => s.state)

describe('phaseRail', () => {
  it('holds at a gate with the phases before it done', () => {
    expect(states([step(0, 0), step(1, 1, 'awaiting_human')], 'awaiting_human')).toEqual(['done', 'waiting', 'upcoming', 'upcoming', 'upcoming', 'upcoming'])
  })

  it('shows a reopened debate as active again, with the gate after it upcoming', () => {
    const steps = [step(0, 0), step(1, 1), step(2, 2), step(3, 3), step(4, 2, 'running')]
    expect(states(steps, 'running')).toEqual(['done', 'done', 'active', 'upcoming', 'upcoming', 'upcoming'])
  })

  it('finishes with the report still writing, then done', () => {
    expect(states([step(5, 4)], 'completed')).toEqual(['done', 'done', 'done', 'done', 'done', 'active'])
    expect(states([step(5, 4)], 'completed', 'done').at(-1)).toBe('done')
  })

  it('marks where a failed run stopped and leaves the rest upcoming', () => {
    expect(states([step(0, 0), step(1, 2, 'failed')], 'failed').slice(0, 4)).toEqual(['done', 'done', 'stopped', 'upcoming'])
  })
})

describe('open items', () => {
  const entry = (eventId: string, speaker: string) => ({ eventId, speaker }) as LedgerEntry
  const ledger = [entry('e1', 'p_chair'), entry('e2', 'p_skeptic'), entry('e3', 'p_chair')]
  const snapshot = { seq: 3, stances: {}, cruxes: [], openItems: { p_technical: ['e1', 'e2'], p_novelty: ['e1'], p_chair: ['e2'] } }

  it('counts a chair item once however many panelists it reached, and only open ones', () => {
    expect(chairOpenItems(snapshot, ledger, 'p_chair').map((e) => e.eventId)).toEqual(['e1'])
  })

  it('lists what panelists asked the chair', () => {
    expect(questionsForChair(snapshot, ledger, 'p_chair').map((e) => e.eventId)).toEqual(['e2'])
  })
})

describe('clipQuote', () => {
  it('keeps a short quote and clips a long one at a word boundary', () => {
    expect(clipQuote('short quote')).toEqual({ text: 'short quote', clipped: false })
    expect(clipQuote('one two three', 9)).toEqual({ text: 'one two', clipped: true })
    expect(clipQuote('one two', 7)).toEqual({ text: 'one two', clipped: false })
  })

  it('cuts an unbroken string at the limit', () => {
    expect(clipQuote('abcdefghij', 4)).toEqual({ text: 'abcd', clipped: true })
  })
})

describe('scoringSeats', () => {
  it('counts the seats that assess or debate, not the chair, the synthesizer or you', () => {
    const seat = (participantId: string, kind: string, capabilities: string[]) => ({ participantId, kind, capabilities }) as unknown as Parameters<typeof scoringSeats>[0][number]
    const lineup = [seat('a', 'ai', ['assess']), seat('b', 'ai', ['respond', 'assess']), seat('s', 'ai', ['synthesize']), seat('c', 'human', ['moderate'])]
    expect(scoringSeats(lineup).map((p) => p.participantId)).toEqual(['a', 'b'])
  })
})
