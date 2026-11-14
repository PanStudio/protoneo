import { describe, expect, it } from 'vitest'
import type { HeadingEntry, Span } from '../source/adapters'
import { exportName, notesBySection, notesMarkdown, opening } from './export'
import type { Note } from './types'

const span = (seq: number, page: number): Span => ({ spanId: `s${seq}`, seq, kind: 'text', text: '', locator: { page } }) as Span
const spans = [span(1, 1), span(2, 2), span(3, 3), span(4, 4)]
const outline = [{ span_id: 's2', title: 'Method', depth: 1 }] as HeadingEntry[]
let made = 0
const note = (body: string, anchor: Partial<Note['anchor']>, edited = false): Note => {
  const at = `2025-01-0${++made}T10:00:00Z`
  return { note_id: body, source_id: 'src', body, created_at: at, updated_at: edited ? '2025-02-01T09:00:00Z' : at, anchor: { span_ids: [], ...anchor } } as Note
}

describe('notesMarkdown', () => {
  const md = notesMarkdown(
    [
      note('Late', { span_ids: ['s3', 's4'], quote: 'two\nlines', quote_status: 'verified' }, true),
      note('Early', { span_ids: ['s1'] }),
      note('Overall', {}),
      note('Unsure', { span_ids: ['s2'], quote: 'not here', quote_status: 'unverified' }),
      note('Lost', { span_ids: ['gone'] }),
    ],
    { title: 'A Study', sourceId: 'src', noun: 'source', spans, outline, exportedAt: new Date('2025-03-01T00:00:00Z') },
  )

  it('groups notes by section in reading order, the whole source first', () => {
    expect(md.startsWith('# Notes on A Study\n\n5 notes on `src`, exported 2025-03-01.')).toBe(true)
    const order = ['## The whole source', '## Before the first section', '## Method', '## Passages no longer in the source'].map((h) => md.indexOf(h))
    expect(order.every((at, i) => at >= 0 && (i === 0 || at > order[i - 1]!))).toBe(true)
    expect(md.indexOf('Unsure')).toBeLessThan(md.indexOf('Late'))
  })

  it('cites quotes to page and span, and flags words not found', () => {
    expect(md).toContain('> two\n> lines\n>\n> — pp. 3–4, s:003 to s:004\n\nLate\n\n*Noted 2025-01-01, edited 2025-02-01.*')
    expect(md).toContain('> — p. 2, s:002 (these words were not found in the source)')
    expect(md).toContain('On p. 1, s:001.\n\nEarly')
  })
})

describe('sections under sections', () => {
  const six = [1, 2, 3, 4, 5, 6].map((n) => span(n, n))
  const ctx = (outline: HeadingEntry[]) => ({ title: 'T', sourceId: 'src', noun: 'paper', spans: six, outline, exportedAt: new Date('2025-03-01T00:00:00Z') })
  const h = (n: number, title: string, depth: number) => ({ span_id: `s${n}`, title, depth }) as HeadingEntry
  const ieee = [h(1, 'I. INTRO', 1), h(2, 'II. METHOD', 1), h(3, 'A. Setup', 2), h(4, 'III. RESULTS', 1), h(5, 'A. Main', 2)]
  const notes = [note('On method', { span_ids: ['s2'] }), note('On setup', { span_ids: ['s3'] }), note('On main', { span_ids: ['s5'] })]

  it('names the section a subsection is in once, where no notes above it have', () => {
    const groups = notesBySection(notes, six, ieee, 'paper')
    expect(groups.map((g) => g.within.map((w) => w.title))).toEqual([[], ['II. METHOD'], ['III. RESULTS']])
    expect(opening(groups).map((o) => o.map((w) => w.title))).toEqual([[], [], ['III. RESULTS']])
    const md = notesMarkdown(notes, ctx(ieee))
    expect(md).toContain('## II. METHOD\n\nOn p. 2, s:002.\n\nOn method')
    expect(md).toContain('### A. Setup\n\nOn p. 3, s:003.\n\nOn setup')
    expect(md).toContain('## III. RESULTS\n\n### A. Main\n\nOn p. 5')
  })

  it('does not hold the sections under a title set above them', () => {
    const titled = [h(1, 'A Paper', 1), h(2, 'Intro', 2), h(4, 'Method', 2), h(5, 'Results', 2)]
    const md = notesMarkdown([note('Here', { span_ids: ['s4'] })], ctx(titled))
    expect(md).toContain('## Method\n\nOn p. 4')
    expect(md).not.toContain('A Paper\n')
  })
})

describe('exportName', () => {
  it('slugs the title, falling back to the id', () => {
    expect(exportName('Attention: Is It All?', 'src')).toBe('notes-attention-is-it-all.md')
    expect(exportName('—', 'src_1')).toBe('notes-src_1.md')
  })
})
