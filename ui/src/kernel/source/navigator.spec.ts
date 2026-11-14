import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h } from 'vue'
import type { HeadingEntry } from './adapters'
import { headingReadKey, pipeTable, sectionRead, type HeadingRead } from './navigator'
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
