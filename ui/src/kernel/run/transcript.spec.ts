import { describe, expect, it } from 'vitest'
import { toolCalls } from './transcript'

describe('toolCalls', () => {
  it('reads search and read calls with their span ids', () => {
    const calls = toolCalls([
      { type: 'llm_call', content: '' },
      {
        type: 'tool_call',
        attempt: 1,
        name: 'source_search',
        arguments: { query: 'latency', k: 2 },
        content: "2 spans match 'latency', best first:\n⟦s:33⟧ ## Evaluation\n⟦s:7⟧ Latency fell by forty percent.",
        spans: ['src_a:00033', 'src_a:00007'],
        error: false,
      },
      {
        type: 'tool_call',
        attempt: 1,
        name: 'source.read',
        arguments: { from_seq: 7, to_seq: 8 },
        content: '⟦s:7⟧ Latency fell\nby forty percent.\n\n⟦s:8⟧ Throughput rose.',
        spans: ['src_a:00007', 'src_a:00008'],
        error: false,
      },
      { type: 'tool_call', name: 'source_read', arguments: { spans: ['s:99'] }, content: 'no span matches', spans: [], error: true },
    ])
    expect(calls.map((c) => [c.name, c.request, c.failed])).toEqual([
      ['source.search', '"latency" (up to 2)', false],
      ['source.read', 's:7 to s:8', false],
      ['source.read', 's:99', true],
    ])
    expect(calls[0]!.headline).toBe("2 spans match 'latency', best first:")
    expect(calls[0]!.lines).toEqual([
      { marker: 's:33', spanId: 'src_a:00033', text: '## Evaluation' },
      { marker: 's:7', spanId: 'src_a:00007', text: 'Latency fell by forty percent.' },
    ])
    expect(calls[1]!.lines.map((l) => [l.spanId, l.text])).toEqual([
      ['src_a:00007', 'Latency fell by forty percent.'],
      ['src_a:00008', 'Throughput rose.'],
    ])
    expect(calls[2]!.lines).toEqual([])
  })
})
