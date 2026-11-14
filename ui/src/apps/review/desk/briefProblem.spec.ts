import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, effectScope, nextTick } from 'vue'
import type { ApiClient, StreamMessage } from '../../../kernel/api/client'
import { kernelServicesKey } from '../../../kernel/services'
import { PROBLEM_QUESTION, useBriefProblem } from './briefProblem'
import PaperSurface from './PaperSurface.vue'

// The room renders the tabs, the brief among them; this one renders none.
vi.mock('../../../kernel/reading/ReadingRoom.vue', async () => ({ default: (await import('vue')).defineComponent({ render: () => null }) }))

const para = (text: string, status: string) => ({ text, citations: [{ span_id: 's1', quote: 'q', status }], grounded: true, unsupported_numbers: [], unverified_quotes: [] })

function setup(stored: boolean) {
  const asked: unknown[] = []
  const exchange = { exchange_id: 'x', conversation_id: 'c', seq: 0, question: PROBLEM_QUESTION, anchor: { span_ids: [] }, status: 'complete', created_at: '', answer: { paragraphs: [para('Held.', 'verified'), para('Not held.', 'unverified')], coverage: 'answered' } }
  const conversation = { conversation_id: 'c', source_id: 'src', run_id: null, title: '§ brief: the problem', exchange_count: 1, created_at: '', updated_at: '' }
  async function* streamPost(_path: string, opts: { body?: unknown }): AsyncGenerator<StreamMessage> {
    asked.push(opts.body)
    yield { event: 'message', id: null, data: JSON.stringify({ event: 'done', exchange }) }
  }
  const api = {
    get: vi.fn(async (path: string) => {
      if (path === '/api/v1/reader') return { role: 'reader', available: true }
      if (path.endsWith('/conversations')) return { items: stored ? [conversation] : [], next_cursor: null }
      return { ...conversation, exchanges: [exchange] }
    }),
    post: vi.fn(async () => conversation),
    streamPost,
  } as unknown as ApiClient
  const app = createApp(defineComponent({ render: () => null }))
  app.provide(kernelServicesKey, { api, apps: [] })
  app.use(createPinia())
  const problem = app.runWithContext(() => effectScope().run(() => useBriefProblem(() => (stored ? 'a' : 'b'), () => true, () => 3))!)
  return { problem, asked }
}

const settle = async () => {
  for (let i = 0; i < 6; i++) await nextTick()
}

describe('useBriefProblem', () => {
  it('reads a kept answer without asking again, and shows only the sentences the paper holds', async () => {
    const { problem, asked } = setup(true)
    await settle()
    expect(asked).toEqual([])
    expect(problem.lines.value.map((l) => [l.head, l.page])).toEqual([['Held.', 3]])
    expect(problem.left.value).toBe(1)
  })

  it('asks once for a paper that has no answer yet', async () => {
    const { problem, asked } = setup(false)
    await settle()
    expect(asked).toEqual([{ question: PROBLEM_QUESTION, span_ids: [], quote: null }])
    expect(problem.lines.value).toHaveLength(1)
  })

  it('is read as the paper surface mounts, with the room\'s reads, not once the brief\'s code is in', () => {
    const get = vi.fn(async (path: string) => (path === '/api/v1/reader' ? { role: 'reader', available: true } : { items: [], next_cursor: null }))
    const app = createApp(PaperSurface, { sourceId: 'src', layers: [], marks: [], inputs: { ledger: [], cruxes: [] }, analysis: null, analysisError: null, who: null })
    app.provide(kernelServicesKey, { api: { get } as unknown as ApiClient, apps: [] })
    app.use(createPinia()).mount(document.createElement('div'))

    expect(get.mock.calls.map(([path]) => path)).toEqual(['/api/v1/sources/{id}/conversations', '/api/v1/reader'])
    app.unmount()
  })
})
