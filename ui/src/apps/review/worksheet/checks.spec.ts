import { describe, expect, it } from 'vitest'
import type { JudgeNote } from '../api'
import type { Worksheet, WorksheetField } from './api'
import { reviewChecks, vagueSentences } from './checks'

const field = (over: Partial<WorksheetField>): WorksheetField => ({
  fieldId: 'f', question: 'Q', instructions: '', kind: 'text', required: true, options: [], value: null,
  origin: null, confirmed: false, panelValue: null, panelSpread: null, panelLabel: null, citations: [],
  suggestion: null, revising: false, reviseError: null, draftSha: null, criterionId: null, seats: {}, ...over,
})
const sheet = (fields: WorksheetField[], over: Partial<Worksheet> = {}): Worksheet => ({
  status: 'draft', packetKey: null, fields, missing: [], blocks: [], rulings: {}, checked: [], approval: null, export: null, cruxes: [], ...over,
})
const MERIT = ['1. Strong reject', '2. Weak reject', '3. Borderline', '4. Weak accept', '5. Strong accept']
const SOUND = ['1. Unsound', '2. Major problems', '3. Minor problems', '4. Mostly sound', '5. Sound']
const merit = (v: number) => field({ fieldId: 'merit', question: 'Overall merit', kind: 'choice', options: MERIT, value: MERIT[v - 1]!, criterionId: 'overall_merit' })
const sound = (v: number) => field({ fieldId: 'sound', question: 'Soundness', kind: 'choice', options: SOUND, value: SOUND[v - 1]!, criterionId: 'soundness' })
const kinds = (s: Worksheet, judged: JudgeNote[] = []) => [...reviewChecks(s, judged).values()].flat().map((h) => `${h.fieldId}:${h.kind}`)

describe('the review of the review', () => {
  it('flags stock phrases only when nothing specific is behind them', () => {
    expect(vagueSentences('The paper is well written. More experiments are needed.').map((v) => v.phrase)).toEqual(['well written', 'more experiments needed'])
    expect(vagueSentences('More experiments are needed on the 1024-rank VPIC run.')).toEqual([])
    expect(vagueSentences('- The related work is incomplete, e.g. Data Elevator is missing.')).toEqual([])
    expect(vagueSentences('Missing related work: burst buffers, DataWarp and Data Elevator.')).toEqual([])
    expect(vagueSentences('Some typos remain on the first page of the paper.').map((v) => v.phrase)).toEqual(['some typos'])
  })

  it('flags a long answer with no passage and no place in the paper behind it', () => {
    const long = 'The approach is promising but the argument is not convincing and the claims go beyond what the design can deliver in practice for real users of these large systems at scale.'
    expect(kinds(sheet([field({ value: long })]))).toEqual(['f:ungrounded'])
    expect(kinds(sheet([field({ value: `${long} See Section 4.` })]))).toEqual([])
    expect(kinds(sheet([field({ value: long, citations: [{ spanId: 's', eventId: null, quote: 'q', status: 'verified' }] })]))).toEqual([])
  })

  it('finds ratings at odds with each other and with the weaknesses', () => {
    expect(kinds(sheet([merit(5), sound(1)]))).toEqual(['merit:contradiction'])
    expect(reviewChecks(sheet([merit(5), sound(1)])).get('merit')![0]!.major).toBe(true)
    expect(kinds(sheet([merit(3), sound(2)]))).toEqual([])
    const weak = field({ fieldId: 'weak', question: 'Weaknesses', value: 'The main result contradicts Table 2.' })
    expect(kinds(sheet([merit(4), weak]))).toEqual(['merit:contradiction'])
    expect(kinds(sheet([merit(1), field({ fieldId: 'weak', question: 'Weaknesses', value: '' })]))).toEqual(['merit:contradiction'])
  })

  it('holds you to your rulings', () => {
    const m = { ...merit(1), seats: { a: MERIT[0]!, b: MERIT[2]! } }
    const ruled = { 'criterion:overall_merit': { side: 'higher' as const, note: '', at: '' } }
    expect(kinds(sheet([m], { rulings: ruled }))).toEqual(['merit:contradiction'])
    expect(kinds(sheet([{ ...m, value: MERIT[2]! }], { rulings: ruled }))).toEqual([])
    const cites = field({ fieldId: 'weak', value: 'It fails.', citations: [{ spanId: 's', eventId: 'e7', quote: 'q', status: 'verified' }] })
    expect(kinds(sheet([cites], { rulings: { 'claim:e7': { side: 'falls', note: '', at: '' } } }))).toEqual(['weak:contradiction'])
  })

  it('keeps a judge finding on the answer it quotes until you change those words', () => {
    const note: JudgeNote = { section: 'Weaknesses', excerpt: 'Fig. 10 shows 1900 s.', type: 'factual_error', severity: 'major', span: 's:134', quote: 'around 600 seconds', explanation: 'It shows 600 s.' }
    const draft = 'Weaknesses here. Fig. 10 shows 1900 s.'
    const weak = field({ fieldId: 'weak', question: 'Weaknesses', value: draft, panelValue: draft, origin: 'panel' })
    const hints = reviewChecks(sheet([weak]), [note]).get('weak')!
    expect(hints.map((h) => [h.kind, h.span, h.major])).toEqual([['judge', 's:134', true]])
    expect(kinds(sheet([{ ...weak, value: 'Weaknesses here. Fig. 10 shows 600 s.', origin: 'you' }]), [note])).toEqual([])
    const score: JudgeNote = { ...note, section: 'Ratings', excerpt: 'Overall merit: Weak reject', type: 'score_mismatch' }
    const m = { ...merit(2), panelValue: MERIT[1]! }
    expect(kinds(sheet([m]), [score])).toEqual(['merit:judge'])
    expect(kinds(sheet([{ ...m, value: MERIT[3]! }]), [score])).toEqual([])
  })

  it('lists the answers with notes in form order, whoever pencilled them', () => {
    const long = 'The approach is promising but the argument is not convincing and the claims go beyond what the design can deliver in practice for real users of these large systems at scale.'
    const strong = field({ fieldId: 'strong', question: 'Strengths', value: long })
    const draft = 'Weaknesses here. Fig. 10 shows 1900 s.'
    const weak = field({ fieldId: 'weak', question: 'Weaknesses', value: draft, panelValue: draft, origin: 'panel' })
    const note: JudgeNote = { section: 'Weaknesses', excerpt: 'Fig. 10 shows 1900 s.', type: 'factual_error', severity: 'major', span: 's:134', quote: 'q', explanation: 'It shows 600 s.' }
    expect([...reviewChecks(sheet([strong, weak]), [note]).keys()]).toEqual(['strong', 'weak'])
  })
})
