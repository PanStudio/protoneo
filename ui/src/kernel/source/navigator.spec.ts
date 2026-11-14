import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h } from 'vue'
import type { HeadingEntry, Span } from './adapters'
import { headingReadKey, pipeTable, sectionPaths, sectionRead, spanLabel, type HeadingRead } from './navigator'
import SourceRail from './SourceRail.vue'

afterEach(() => document.body.replaceChildren())

describe('sectionRead', () => {
  it('reads a section once every part with words is read, and partly once any part was opened', () => {
    expect(sectionRead(['read', null, 'read'])).toBe('read')
    expect(sectionRead(['read', 'unread'])).toBe('skimmed')
    expect(sectionRead(['unread', 'skimmed'])).toBe('skimmed')
    expect(sectionRead(['unread', null])).toBe('unread')
    expect(sectionRead([null])).toBeNull()
  })
})

describe('pipeTable', () => {
  it('reads the table out of a span that also holds its caption, and nothing out of prose', () => {
    const text = 'TABLE IV: Scheduler trade-off. Latencies in ms.\n\n| Wkld. | Sched. | Mean/Peak |\n|---|---|---|\n| NAND-E | none | 6.5/10.1 |'
    expect(pipeTable(text)).toEqual([['Wkld.', 'Sched.', 'Mean/Peak'], ['NAND-E', 'none', '6.5/10.1']])
    expect(pipeTable('A paragraph | with a pipe.\nAnd another line.')).toBeNull()
    expect(pipeTable('| a |\n| 1 |\nA note between.\n| b |\n| 2 |')).toBeNull()
  })
})

describe('sectionPaths', () => {
  it('names the sections by the outline, not the headings the parse took from a figure, and never the title', () => {
    const span = (seq: number, path: string[]): Span =>
      ({ spanId: `s${seq}`, seq, kind: 'paragraph', text: '', locator: { page: 1, sectionPath: path } }) as unknown as Span
    const head = (seq: number, title: string, depth: number): HeadingEntry => ({ span_id: `s${seq}`, title, depth, page: 1 }) as HeadingEntry
    const outline = [head(0, 'The Title', 1), head(2, 'I. INTRODUCTION', 1), head(3, 'A. Setup', 2), head(6, 'II. METHOD', 1)]
    const spans = [span(0, []), span(1, ['The Title']), span(2, []), span(3, []), span(4, ['(a) A panel label']), span(5, ['environment.']), span(6, [])]
    const paths = sectionPaths(outline, spans, 'The  title')
    expect(paths.get('s1')).toEqual([])
    expect(paths.get('s4')).toEqual(['I. Introduction', 'A. Setup'])
    expect(paths.get('s5')).toEqual(['I. Introduction', 'A. Setup'])
    expect(paths.get('s6')).toEqual(['II. Method'])
    expect(spanLabel(spans[5]!, paths.get('s5'))).toBe('s:005 · p. 1 · A. Setup')
    expect(spanLabel(spans[1]!, paths.get('s1'))).toBe('s:001 · p. 1')
    expect(spanLabel(spans[5]!)).toBe('s:005 · p. 1 · environment.')
  })
})

describe('SourceRail', () => {
  it("marks each top section by its own reading and its subsections'", () => {
    const head = (span_id: string, depth: number): HeadingEntry => ({ span_id, title: span_id, depth, page: 1 }) as HeadingEntry
    const outline = [head('Intro', 1), head('Method', 1), head('Method.a', 2), head('Results', 1), head('Close', 1)]
    const state: Record<string, HeadingRead> = { Intro: 'read', Method: 'read', 'Method.a': 'unread', Results: 'unread', Close: null }
    const root = document.body.appendChild(document.createElement('div'))
    createApp({ render: () => h(SourceRail, { outline, currentSpanId: null }) })
      .provide(headingReadKey, (id: string) => state[id] ?? null)
      .mount(root)
    const ticks = [...root.querySelectorAll('.tick')]
    expect(ticks.map((t) => [...t.classList].filter((c) => c !== 'tick'))).toEqual([['read'], ['skimmed'], ['unread'], []])
    expect(ticks.map((t) => t.querySelector('.name')?.textContent)).toEqual(['Intro · read', 'Method · partly read', 'Results', 'Close'])
  })
})
