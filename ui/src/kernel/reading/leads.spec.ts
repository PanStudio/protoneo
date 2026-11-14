import { describe, expect, it } from 'vitest'
import type { HeadingEntry, Span } from '../source/adapters'
import { clip, firstSentence } from './leads'
import { probes, unasked, unreadLeads } from './roomLeads'
import { sectionsOf } from './sections'

const span = (seq: number, text: string, page = 1): Span => ({
  spanId: `s:${seq}`,
  seq,
  kind: 'text',
  text,
  locator: { page, bbox: null, charStart: null, charEnd: null, file: null, lineStart: null, lineEnd: null, sectionPath: [] },
})
const head = (seq: number, title: string): HeadingEntry => ({ span_id: `s:${seq}`, title, depth: 1 })
const words = (n: number) => Array.from({ length: n }, () => 'w').join(' ')

const sections = sectionsOf(
  [head(1, 'Intro'), head(3, 'Method'), head(5, 'Results')],
  [span(1, 'Intro'), span(2, words(40)), span(3, 'Method'), span(4, words(100), 2), span(5, 'Results', 3), span(6, words(100), 3)],
)

describe('ask leads', () => {
  it('cuts at a word and takes the first sentence only', () => {
    expect(clip('a  short line', 20)).toBe('a short line')
    expect(clip('the quick brown fox jumps over', 18)).toBe('the quick brown…')
    expect(firstSentence('Run it with three seeds; Report the spread. Then compare.')).toBe('Run it with three seeds.')
    expect(firstSentence('Is e.g. this one sentence? Yes.')).toBe('Is e.g. this one sentence?')
  })

  it('puts the title first in every question, so it titles the conversation', () => {
    for (const p of probes('paper')) expect(p.question.startsWith(p.title)).toBe(true)
    expect(probes('repository')[3]!.title).toBe('What does the repository admit it cannot show?')
  })

  it('leads to the sections the review cites that the reader has not read, the most cited first', () => {
    const relied = new Map([['s:2', 1], ['s:4', 2], ['s:6', 3], ['s:5', 1]])
    const leads = unreadLeads(sections, { total: 60, sections: { 's:5': 5, 's:3': 60 } }, relied)
    expect(leads.map((l) => l.why)).toEqual(['Skimmed · the review cites it 4×', 'Not read yet · the review cites it 1×'])
    expect(leads[0]!.title).toBe('What does “Results” establish?')
    expect(leads[0]!.about).toEqual({ spanIds: ['s:5', 's:6'], quote: null, page: 3 })
    expect(unreadLeads(sections, { total: 0, sections: {} }, new Map())).toEqual([])
  })

  it('drops what was asked and repeats of a title', () => {
    const [a, b] = probes('paper')
    expect(unasked([a!, b!, { ...a!, question: 'other' }], new Set([b!.question]))).toEqual([a])
  })
})
