import { describe, expect, it } from 'vitest'
import type { WorksheetField } from './api'
import { answerBasis, answerMode, judgeBody, judgeSaid } from './judging'

const field = (over: Partial<WorksheetField>): WorksheetField => ({
  fieldId: 'f',
  question: 'Q',
  instructions: '',
  kind: 'text',
  required: true,
  options: [],
  value: null,
  origin: null,
  confirmed: false,
  panelValue: null,
  panelSpread: null,
  panelLabel: null,
  citations: [],
  suggestion: null,
  revising: false,
  reviseError: null,
  draftSha: null,
  criterionId: null,
  seats: {},
  ...over,
})

describe('judging keys', () => {
  const draft = field({ value: 'Draft words.', origin: 'panel', panelValue: 'Draft words.' })

  it('acts on a text draft only through the buttons it offers', () => {
    expect(judgeBody(draft, 'accept')).toEqual({ confirmed: true })
    expect(judgeBody(draft, 'aside')).toEqual({ value: '' })
    expect(judgeBody(draft, 'undo')).toBeNull()
    const accepted = { ...draft, confirmed: true }
    expect(answerMode(accepted)).toBe('accepted')
    expect(judgeBody(accepted, 'accept')).toBeNull()
    expect(judgeBody(accepted, 'undo')).toEqual({ confirmed: false })
    const aside = { ...draft, value: '', origin: 'you' as const }
    expect(answerMode(aside)).toBe('aside')
    expect(judgeBody(aside, 'undo')).toEqual({ value: null })
  })

  it('never undoes your own edit or touches an answer with no draft', () => {
    const edited = { ...draft, value: 'My words.', origin: 'you' as const, confirmed: true }
    expect(answerMode(edited)).toBe('edited')
    expect(['accept', 'aside', 'undo'].map((a) => judgeBody(edited, a as 'accept'))).toEqual([null, null, null])
    expect(judgeBody(field({}), 'accept')).toBeNull()
    expect(judgeBody(field({ kind: 'confirm' }), 'accept')).toBeNull()
  })

  it("takes the panel's median on a rating, and clears your rating on undo", () => {
    const rating = field({ kind: 'choice', options: ['1. No', '2. Yes'], panelValue: '2. Yes' })
    expect(judgeBody(rating, 'accept')).toEqual({ value: '2. Yes' })
    expect(judgeBody({ ...rating, value: '2. Yes' }, 'accept')).toBeNull()
    expect(judgeBody({ ...rating, value: '1. No' }, 'undo')).toEqual({ value: null })
    expect(judgeBody(rating, 'aside')).toBeNull()
  })

  it("names the panel's tally as the run's rule took it: a median when ordered, else the majority", () => {
    const merit = field({ kind: 'choice', options: ['1. Reject', '2. Accept'], panelValue: '2. Accept' })
    expect(judgeSaid(merit, 'accept', 'Merit')).toBe("Merit: the panel's median is your rating.")
    const venue = field({ kind: 'choice', options: ['Accept', 'Reject'], panelValue: 'Accept' })
    expect(judgeSaid({ ...venue, options: ['Yes (it is)', 'No (it is not)'] }, 'accept', 'Artifact')).toBe("Artifact: the panel's majority is your rating.")
    expect(judgeSaid({ ...venue, options: ['Yes (it is)', 'No (it is not)'], panelSpread: 1 }, 'accept', 'Artifact')).toBe("Artifact: the panel's median is your rating.")
  })
})

describe('answer basis', () => {
  it('names each seat once and the cited points the panel still disputes', () => {
    const cite = (eventId: string | null) => ({ spanId: 's', eventId, quote: 'q', status: 'verified' })
    const f = field({ citations: [cite('e1'), cite('e2'), cite('e1'), cite(null), cite('e9')] })
    const speaker = (id: string) => ({ e1: 'Skeptic', e2: 'Technical', e9: 'Skeptic' })[id] ?? null
    expect(answerBasis(f, speaker, ['claim:e2', 'criterion:merit'])).toEqual({ seats: ['Skeptic', 'Technical'], disputed: ['e2'] })
  })
})
