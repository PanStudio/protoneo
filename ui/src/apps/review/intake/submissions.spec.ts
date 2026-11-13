import { describe, expect, it } from 'vitest'
import type { AiTextReport } from '../../../kernel/reading/types'
import { aiSeatNote, intakeCounts, intakeState, type SubmissionView } from './submissions'
import { intakeRail, readingProgress } from './progress'

const view = (statuses: string[], compliance: boolean): SubmissionView => ({
  submission: { submission_id: 's', program_id: 'p', title: 't', source_ids: statuses.map((_, i) => `src${i}`), created_at: '' },
  sources: statuses.map((status, i) => ({ source_id: `src${i}`, title: `f${i}`, mime: 'text/plain', status })),
  compliance: compliance ? { program_id: 'p', source_ids: [], pages: null, words: 0, checks: [], version: 4 } : null,
})

describe('intakeState', () => {
  it('waits for every source and for compliance before the panel may start', () => {
    expect(intakeState(view(['ready', 'parsing'], false))).toEqual({ kind: 'parsing', done: 1, total: 2 })
    expect(intakeState(view(['ready', 'ready'], false)).kind).toBe('parsing')
    expect(intakeState(view(['ready', 'ready'], true)).kind).toBe('ready')
  })

  it('reports a failed file even while others parse', () => {
    expect(intakeState(view(['failed', 'parsing'], false))).toEqual({ kind: 'failed', titles: ['f0'] })
  })

  it('uses completed object counts and does not invent page progress while parsing', () => {
    const pending = view(['parsing'], false)
    expect(readingProgress({ status: 'parsing', progress: { stage: 'figures', done: 2, total: 5 } }, pending)).toEqual({ label: 'Describing figures', done: 2, total: 5 })
    expect(readingProgress({ status: 'parsing', progress: { stage: 'parsing', done: 0, total: 0 } }, pending)).toMatchObject({ done: null, total: null })
    expect(intakeRail(pending, null, null).map((s) => s.state)).toEqual(['done', 'running', 'queued'])
    expect(intakeRail(view(['failed'], false), null, null)[1]!.state).toBe('failed')
    expect(intakeRail(view(['ready'], true), null, null)[1]!.state).toBe('done')
    expect(readingProgress({ status: 'ready', progress: { stage: 'figures', done: 5, total: 5 } }, view(['ready'], false))).toMatchObject({ label: 'Checking the paper', done: null })
    expect(intakeCounts({ objects: [], references: [] }, { status: 'none', stages: [], nodes: [] })).not.toContain('claims')
  })

  it('frames cloud seats by what the authors disclosed, never blocking', () => {
    const result = (disclosed: boolean, vendors: string[], likelihood: number): AiTextReport[] => [{
      version: 'patterns-3', source_id: 'src0', likelihood, confidence: 'medium', band: 'mixed', basis: 'style', summary: '', words: 5000,
      style_likelihood: likelihood, style_ceiling: 85, disclosure: { disclosed, denied: false, scopes: [], vendors, statements: [] },
      signals: [], sections_measured: 0, sections_recurring: 0, sections: [], passages: [], limits: [],
    }]
    expect(aiSeatNote([], 2)).toBeNull()
    expect(aiSeatNote(result(true, ['OpenAI'], 90), 0)).toBeNull()
    expect(aiSeatNote(result(true, ['OpenAI', 'Anthropic'], 90), 2)).toContain('disclose using OpenAI, Anthropic. The 2 cloud seats send')
    expect(aiSeatNote(result(false, [], 47), 1)).toMatch(/^No AI-use statement.*The cloud seat sends.*47\/100/)
    expect(aiSeatNote(result(false, [], 20), 1)).not.toContain('/100')
  })
})
