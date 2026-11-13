import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, type App } from 'vue'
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
