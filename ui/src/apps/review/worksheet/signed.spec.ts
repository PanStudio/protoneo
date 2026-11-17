import { describe, expect, it } from 'vitest'
import type { Worksheet, WorksheetField } from './api'
import { coverage, fileStem, finalScores, orderedRulings, signatureStatus, signedReview, whenSaid } from './signed'

const field = (over: Partial<WorksheetField>): WorksheetField => ({
  fieldId: 'f', question: 'Q', instructions: '', kind: 'text', required: true, options: [], value: null,
  origin: null, confirmed: false, panelValue: null, panelSpread: null, panelLabel: null, citations: [],
  suggestion: null, revising: false, reviseError: null, draftSha: null, criterionId: null, seats: {}, ...over,
})
const MERIT = ['1. Reject', '2. Weak reject', '3. Borderline', '4. Accept']
const sheet: Worksheet = {
  status: 'ready', packetKey: null, missing: [], blocks: [], rulings: {}, checked: ['v1'], approval: null, export: null, cruxes: [],
  fields: [
    field({ fieldId: 'summary', question: 'Summary (required)', value: 'Draft.', origin: 'panel', confirmed: true, panelValue: 'Draft.' }),
    field({ fieldId: 'weak', question: 'Weaknesses', value: 'Mine.', origin: 'you', confirmed: true, panelValue: 'Draft.' }),
    field({ fieldId: 'own', question: 'Comments to the committee', value: 'Private.', origin: 'you', confirmed: true }),
    field({ fieldId: 'later', question: 'Strengths', value: 'Unread draft.', origin: 'panel', confirmed: false, panelValue: 'Unread draft.' }),
    field({ fieldId: 'merit', question: 'Overall merit', kind: 'choice', options: MERIT, value: MERIT[2]!, origin: 'you', confirmed: true, panelValue: MERIT[1]!, criterionId: 'overall_merit' }),
    field({ fieldId: 'expertise', question: 'Reviewer Expertise (required)', kind: 'choice', options: ['1. Outsider', '2. Expert'], value: '2. Expert', origin: 'you', confirmed: true }),
  ],
}

describe('sign-off', () => {
  it('lists your rulings in form order, then the disputed points as raised, not by id', () => {
    const r = (side: 'higher' | 'lower' | 'holds') => ({ side, note: '', at: '2026-11-14T00:00:00Z' })
    const ruled: Worksheet = {
      ...sheet,
      fields: [field({ fieldId: 'merit', criterionId: 'overall_merit' }), field({ fieldId: 'sound', criterionId: 'soundness' }), field({ fieldId: 'nov', criterionId: 'novelty' })],
      cruxes: ['claim:e9', 'claim:e2', 'criterion:novelty', 'criterion:overall_merit', 'criterion:soundness'],
      rulings: { 'claim:e2': r('holds'), 'claim:e9': r('holds'), 'criterion:novelty': r('higher'), 'criterion:overall_merit': r('lower'), 'criterion:soundness': r('lower') },
    }
    expect(orderedRulings(ruled).map(([id]) => id)).toEqual(['criterion:overall_merit', 'criterion:soundness', 'criterion:novelty', 'claim:e9', 'claim:e2'])
  })

  it('counts only what you made yours, as the approval does', () => {
    expect(coverage(sheet)).toEqual({ accepted: 1, edited: 1, written: 1, rated: 2 })
  })

  it('scores only what the panel rates; your expertise is not a score of the paper', () => {
    expect(finalScores(sheet).map((s) => [s.name, s.yours, s.median])).toEqual([['Overall merit', 2, 1]])
  })

  it('writes the signed review from your answers only', () => {
    const md = signedReview({
      title: 'Kestrel', signedAt: '14 Nov 2026', sheet,
      rulings: [{ title: 'Overall merit', side: 'higher', score: '3 · Borderline', note: 'The design stands.' }],
      items: [
        { itemId: 'v1', kind: 'external', title: 'A claim about other work', detail: 'Beats Data Elevator.', spanId: null, eventId: null, fieldIds: [] },
        { itemId: 'v2', kind: 'proof', title: 'The proof of Theorem 2', detail: 'Theorem 2.', spanId: null, eventId: null, fieldIds: [] },
      ],
    })
    expect(md).toContain('## Summary\n\nDraft.')
    expect(md).toContain('## Comments to the committee (committee only)')
    expect(md).not.toContain('Unread draft.')
    expect(md).toContain("**3. Borderline** (the panel's median: 2. Weak reject)")
    expect(md).toContain('- Overall merit: with the higher score (3 · Borderline). The design stands.')
    expect(md).toContain('- [x] A claim about other work')
    expect(md).toContain('- [ ] The proof of Theorem 2')
  })

  it('says when you signed inside a sentence', () => {
    const now = new Date(2026, 10, 14, 21, 0)
    expect(whenSaid(new Date(2026, 10, 14, 20, 37).toISOString(), now)).toBe('today at 20:37')
    expect(whenSaid(new Date(2026, 10, 13, 9, 0).toISOString(), now)).toBe('yesterday')
    expect(whenSaid(new Date(2026, 10, 2, 9, 0).toISOString(), now)).toMatch(/^on .*2/)
  })

  it('names the file after the paper', () => {
    expect(fileStem('Kestrel: A Tier-Aware Burst Buffer for Parallel I/O')).toBe('kestrel-a-tier-aware-burst-buffer-for-parallel-i-o')
    expect(fileStem('Kestrel: A Tier-Aware Distributed Burst Buffer for Parallel Scientific I/O')).toBe('kestrel-a-tier-aware-distributed-burst-buffer-for-parallel')
    expect(fileStem('???')).toBe('review')
  })

  it('reads signed, not exported, when the signature was the export', () => {
    const signedAt = { at: '2026-11-13T23:21:00Z', counts: {}, current: true }
    expect(signatureStatus({ ...sheet, status: 'exported', approval: signedAt })).toEqual(['completed', 'Signed'])
    expect(signatureStatus({ ...sheet, status: 'exported', packetKey: 'p7', approval: signedAt })).toEqual(['completed', 'Exported'])
    expect(signatureStatus({ ...sheet, status: 'ready', approval: { ...signedAt, current: false } })).toEqual(['awaiting_human', 'Changed since you signed'])
    expect(signatureStatus({ ...sheet, missing: ['summary'] })).toEqual(['draft', 'Draft'])
    const stale = { at: '2026-11-12T10:00:00Z', snapshot: 'a1b2c3d4e5f6', current: false }
    expect(signatureStatus({ ...sheet, status: 'ready', packetKey: 'p7', approval: signedAt, export: stale })).toEqual(['awaiting_human', 'Changed since export'])
  })
})
