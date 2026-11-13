import { createPinia } from 'pinia'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ApiClient } from '../api/client'
import { kernelServicesKey } from '../services'
import type { NoteSendBody, SentEvent } from './send'
import SendNote from './SendNote.vue'
import type { Note } from './types'

const Empty = defineComponent({ render: () => null })
const note = { note_id: 'n1', source_id: 'src', body: 'Is the  gain\nreal?', created_at: '', updated_at: '', anchor: { span_ids: [] } } as Note
const participants = [
  { participant_id: 'you', role: 'chair', kind: 'human' },
  { participant_id: 'm1', role: 'skeptic', kind: 'ai', model: 'gpt-x' },
  { participant_id: 'c1', role: 'clerk', kind: 'ai', capabilities: ['clerk'] },
]
const flush = async () => {
  for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r))
  await nextTick()
}

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.setAttribute('open', '')
  }
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
    this.removeAttribute('open')
  }
})

let root: HTMLElement | null = null
afterEach(() => root?.remove())

async function mount(status: string) {
  const send = vi.fn(async (_id: string, _body: NoteSendBody) => ({ event_id: 'e42', kind: 'question', verification: 'not_applicable', citations: [] }) as unknown as SentEvent)
  const api = {
    get: vi.fn(async (path: string) => (path === '/api/v1/runs/{id}' ? { run_id: 'r1', status, spec: { participants } } : { items: [], next_cursor: null })),
  } as unknown as ApiClient
  const app = createApp({ render: () => h(SendNote, { note, runId: 'r1', sourceId: 'src', send, open: true }) })
  app.provide(kernelServicesKey, { api, apps: [] })
  app.use(createPinia())
  app.use(createRouter({ history: createMemoryHistory(), routes: [{ path: '/runs/:runId', name: 'run', component: Empty }, { path: '/:rest(.*)*', component: Empty }] }))
  root = document.createElement('div')
  document.body.append(root)
  app.mount(root)
  await flush()
  return { send, root }
}

const button = (el: HTMLElement, text: string) => [...el.querySelectorAll('button')].find((b) => b.textContent?.trim() === text)!

describe('SendNote', () => {
  it('previews the event, sends exactly the chosen kind and addressees, and shows the record', async () => {
    const { send, root } = await mount('running')
    expect([...root.querySelectorAll('.who')].map((l) => l.textContent?.trim())).toEqual(['skepticgpt-x'])
    const box = root.querySelector<HTMLInputElement>('.who input')!
    box.click()
    await nextTick()
    expect(root.querySelector('.preview .line')?.textContent?.replace(/\s+/g, ' ').trim()).toBe('chair · question · to skeptic · #intervention')
    expect(root.querySelector('.preview .text')?.textContent).toBe('Is the gain real?')

    button(root, 'Send question').click()
    await flush()
    expect(send).toHaveBeenCalledWith('n1', { run_id: 'r1', kind: 'question', addressed_to: ['m1'] })
    expect(root.querySelector('.done')?.textContent).toContain('e42')
  })

  it('sends a note to no one in particular', async () => {
    const { send, root } = await mount('paused')
    root.querySelector<HTMLInputElement>('.who input')!.click()
    root.querySelector<HTMLInputElement>('input[value="note"]')!.click()
    await nextTick()
    expect(root.querySelector('.who')).toBeNull()
    button(root, 'Send note').click()
    await flush()
    expect(send).toHaveBeenCalledWith('n1', { run_id: 'r1', kind: 'note', addressed_to: [] })
  })

  it('refuses a run that has ended', async () => {
    const { send, root } = await mount('completed')
    expect(root.querySelector('.stop')?.textContent).toMatch(/has ended/)
    expect(button(root, 'Send question').disabled).toBe(true)
    expect(send).not.toHaveBeenCalled()
  })
})
