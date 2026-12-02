import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, type App } from 'vue'
import { writerSteps } from './steps'
import type { WriteEvent, WriteTurn } from './store'
import TurnActivity from './TurnActivity.vue'

let app: App | null = null
let host: HTMLElement | null = null

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
})

const ev = (id: number, body: Record<string, unknown>): WriteEvent => ({ event_id: id, turn_id: 'wt_1', created_at: '2026-11-12T10:00:00Z', body })

function mount(status: string, events: WriteEvent[]) {
  const turn = { turn_id: 'wt_1', status, changed_files: ['a.tex'], error: null } as unknown as WriteTurn
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(TurnActivity, { turn, events, following: false }) })
  app.mount(host)
  return [...host.querySelectorAll('.timeline .pn-status')].map((el) => [el.className.match(/tone-(\w+)/)?.[1], el.textContent?.trim()])
}

describe('TurnActivity', () => {
  it('draws the live lamp only on the status the turn is still in', () => {
    const events = [ev(1, { type: 'write_status', status: 'running' }), ev(2, { type: 'write_status', status: 'completed' })]
    expect(mount('completed', events)).toEqual([
      ['muted', 'Turn started'],
      ['ok', 'Turn completed'],
    ])
  })

  it('keeps the lamp live while the turn runs', () => {
    expect(mount('running', [ev(1, { type: 'write_status', status: 'running' })])).toEqual([['live', 'Turn running']])
  })
})

describe('writerSteps', () => {
  it('folds the stream into what the writer did and drops the framing', () => {
    const steps = writerSteps([
      ev(1, { type: 'turn_start' }),
      ev(2, { type: 'message_update', assistantMessageEvent: { type: 'thinking_delta', delta: 'The abstract is ' } }),
      ev(3, { type: 'message_update', assistantMessageEvent: { type: 'thinking_delta', delta: 'short.' } }),
      ev(4, { type: 'message_update', assistantMessageEvent: { type: 'text_delta', delta: 'Done' } }),
      ev(5, { type: 'message_end', message: { role: 'assistant', content: [{ type: 'text', streamed: true }] } }),
      ev(6, { type: 'tool_execution_start', toolCallId: 'a', toolName: 'grep', args: { pattern: 'Method', path: '.' } }),
      ev(7, { type: 'tool_execution_start', toolCallId: 'b', toolName: 'edit', args: { path: 'paper.md' } }),
      ev(8, { type: 'tool_execution_end', toolCallId: 'a', isError: false, outcome: 'ok', decision: 'allowed' }),
      ev(9, { type: 'tool_execution_end', toolCallId: 'b', isError: true, result: { content: [{ type: 'text', text: 'oldText not found\nmore' }] } }),
      ev(10, { type: 'turn_start' }),
      ev(11, { type: 'message_end', message: { role: 'assistant', content: [{ type: 'text', text: 'Said at once.' }] } }),
      ev(12, { type: 'pancode_telemetry', record: {} }),
      ev(13, {
        type: 'run_end', outcome: 'succeeded', startedAt: '2026-01-01T00:00:00Z', endedAt: '2026-01-01T00:00:07Z',
        usage: { main: { facts: { totalTokens: { kind: 'measured', value: 25853 } } } },
      }),
    ])
    expect(steps.map((s) => [s.act, s.detail, s.failed ?? false])).toEqual([
      ['Thought', 'The abstract is short.', false],
      ['Said', 'Done', false],
      ['Searched for “Method”', '', false],
      ['Edited paper.md', 'oldText not found', true],
      ['Said', 'Said at once.', false],
      ['The writer finished', '2 tool calls · 25,853 tokens · 7 s', false],
    ])
  })

  it('streams the deltas the main agent sends at the top level', () => {
    const steps = writerSteps([
      ev(1, { type: 'turn_start' }),
      ev(2, { type: 'thinking_delta', delta: 'Check ' }),
      ev(3, { type: 'thinking_delta', delta: 'the abstract.' }),
      ev(4, { type: 'text_delta', delta: 'Do' }),
      ev(5, { type: 'text_delta', delta: 'ne.' }),
      ev(6, { type: 'message_end', message: { role: 'assistant', content: [{ type: 'text', text: 'Done.' }] } }),
    ])
    expect(steps.map((s) => [s.act, s.detail])).toEqual([['Thought', 'Check the abstract.'], ['Said', 'Done.']])
  })
})
