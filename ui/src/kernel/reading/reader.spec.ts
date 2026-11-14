import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, nextTick } from 'vue'
import type { ApiClient, StreamMessage } from '../api/client'
import { ApiError } from '../api/problem'
import { kernelServicesKey } from '../services'
import { useConnectionStore } from '../stores/connection'
import { useNotesStore } from './notes'
import { useReaderStore } from './reader'
import type { ReaderExchange } from './types'

const Empty = defineComponent({ render: () => null })
const settle = async () => {
  for (let i = 0; i < 5; i++) await nextTick()
}

const exchange = (over: Partial<ReaderExchange> = {}): ReaderExchange => ({
  exchange_id: 'x1',
  conversation_id: 'c1',
  seq: 0,
  question: 'What is W?',
  anchor: { span_ids: ['s1'], quote: 'W' },
  status: 'answering',
  created_at: '2026-11-12T00:00:00Z',
  ...over,
})

function setup(frames: object[], get: (path: string) => unknown = () => ({ items: [], next_cursor: null })) {
  const calls: { path: string; body?: unknown }[] = []
  async function* streamPost(path: string, opts: { body?: unknown }): AsyncGenerator<StreamMessage> {
    calls.push({ path, body: opts.body })
    for (const f of frames) yield { event: 'message', id: null, data: JSON.stringify(f) }
  }
  const api = {
    get: vi.fn(async (path: string) => get(path)),
    post: vi.fn(async (path: string, opts: { body?: unknown }) => {
      calls.push({ path, body: opts.body })
      return { conversation_id: 'c1', source_id: 'src', run_id: 'run1', title: 'What is W?', exchange_count: 0, created_at: '', updated_at: '' }
    }),
    patch: vi.fn(async () => {
      throw new ApiError({ type: 'about:blank', title: 'Not Implemented', status: 501 })
    }),
    streamPost,
  } as unknown as ApiClient
  const app = createApp(Empty)
  app.provide(kernelServicesKey, { api, apps: [] })
  app.use(createPinia())
  return { app, calls, api }
}

describe('reader store', () => {
  it('refuses a selection past the server limits before sending anything', async () => {
    const { app, calls } = setup([])
    const store = app.runWithContext(() => useReaderStore('src', null))
    await store.ask('Why?', { spanIds: Array.from({ length: 51 }, (_, i) => `s${i}`), quote: null, page: 1 })
    expect(store.askError).toMatch(/more than 50 spans/)
    await store.ask('Why?', { spanIds: ['s1'], quote: 'x'.repeat(4001), page: 1 })
    expect(store.askError).toMatch(/longer than 4000 characters/)
    expect(calls).toEqual([])
  })

  it('opens a conversation bound to the run, streams, and keeps only the verified exchange', async () => {
    const final = exchange({ status: 'complete' })
    const { app, calls } = setup([
      { event: 'started', exchange: exchange() },
      { event: 'delta', exchange_id: 'x1', attempt: 1, paragraph: 0, text: 'draft' },
      { event: 'done', exchange: final },
    ])
    const store = app.runWithContext(() => useReaderStore('src', 'run1'))
    await store.ask('What is W?', { spanIds: ['s1'], quote: 'W', page: 2 })

    expect(calls.map((c) => c.path)).toEqual(['/api/v1/sources/{id}/conversations', '/api/v1/conversations/{conversation_id}/exchanges'])
    expect(calls[0]?.body).toMatchObject({ run_id: 'run1' })
    expect(calls[1]?.body).toEqual({ question: 'What is W?', span_ids: ['s1'], quote: 'W' })
    expect(store.live).toBeNull()
    expect(store.current?.exchanges).toEqual([final])
  })

  it('reads back an exchange whose stream closed without a final event', async () => {
    const { app } = setup([{ event: 'started', exchange: exchange() }], () => exchange({ status: 'interrupted' }))
    const store = app.runWithContext(() => useReaderStore('src'))
    await store.ask('What is W?', null)
    expect(store.current?.exchanges.map((e) => e.status)).toEqual(['interrupted'])
  })

  it('keeps a topic conversation apart from the reader’s own, and finds it again by its title in one read', async () => {
    const convo = (id: string, title: string, at: string) => ({ conversation_id: id, source_id: 'src', run_id: null, title, exchange_count: 1, created_at: at, updated_at: at })
    const items = [convo('mine', 'What is W?', '1'), convo('brief', '§ problem', '2')]
    const kept = { ...convo('brief', '§ problem', '2'), exchanges: [exchange({ exchange_id: 'b2', seq: 1 }), exchange({ exchange_id: 'b1', seq: 0 })] }
    const get = (path: string) =>
      path === '/api/v1/reader' ? { role: 'reader', available: true } : path.endsWith('/conversations') ? { items, next_cursor: null } : path.endsWith('/latest') ? kept : { ...convo(path, '', '0'), exchanges: [] }
    const { app, api } = setup([], get)
    const yours = app.runWithContext(() => useReaderStore('src'))
    const topic = app.runWithContext(() => useReaderStore('src', null, 'problem'))
    await Promise.all([yours.load(), topic.load()])
    expect(yours.conversations.map((c) => c.conversation_id)).toEqual(['mine'])
    expect(topic.conversations.map((c) => c.conversation_id)).toEqual(['brief'])
    expect(topic.current?.exchanges.map((e) => e.exchange_id)).toEqual(['b1', 'b2'])
    const reads = vi.mocked(api.get).mock.calls.map(([path, opts]) => [path, (opts as { query?: object } | undefined)?.query])
    expect(reads).toContainEqual(['/api/v1/sources/{id}/conversations/latest', { title: '§ problem', run_id: undefined }])
    expect(reads.filter(([path]) => path === '/api/v1/conversations/{conversation_id}')).toHaveLength(1)
  })

  it('asks for the conversations without waiting on the reader, whose refusal still decides', async () => {
    const asked: string[] = []
    let refuse = (): void => undefined
    const { app } = setup([], (path) => {
      asked.push(path)
      if (path !== '/api/v1/reader') return Promise.reject(new ApiError({ type: 'about:blank', title: 'Gone', status: 500 }))
      return new Promise((_, reject) => {
        refuse = () => reject(new ApiError({ type: 'about:blank', title: 'Not Implemented', status: 501 }))
      })
    })
    const store = app.runWithContext(() => useReaderStore('src'))
    const loading = store.load()
    await Promise.resolve()
    expect(asked).toEqual(['/api/v1/sources/{id}/conversations', '/api/v1/reader'])
    refuse()
    await loading
    expect(store.status).toBe('unavailable')
  })
})

describe('notes store', () => {
  it('says a route that is not built yet is unavailable, and rolls back a refused edit', async () => {
    const { app } = setup([], () => {
      throw new ApiError({ type: 'about:blank', title: 'Not Implemented', status: 501 })
    })
    const store = app.runWithContext(() => useNotesStore('src'))
    await store.load()
    expect(store.status).toBe('unavailable')

    store.notes = [{ note_id: 'n1', source_id: 'src', anchor: { span_ids: ['s1'] }, body: 'old', created_at: '', updated_at: '' }]
    await expect(store.update('n1', 'new')).rejects.toBeInstanceOf(ApiError)
    expect(store.notes[0]?.body).toBe('old')
  })

  it('reads again by itself when the server returns after a failed read, and only then', async () => {
    let down = true
    const { app, api } = setup([], () => {
      if (down) throw new ApiError({ type: 'about:blank', title: 'Bad Gateway', status: 502 })
      return { items: [], next_cursor: null }
    })
    const store = app.runWithContext(() => useNotesStore('src'))
    const connection = app.runWithContext(() => useConnectionStore())
    await store.load()
    expect(store.status).toBe('error')

    down = false
    connection.unreachable()
    connection.reached()
    await settle()
    expect(store.status).toBe('ready')
    const reads = (api.get as ReturnType<typeof vi.fn>).mock.calls.filter(([path]) => String(path).includes('/notes')).length

    connection.unreachable()
    connection.reached()
    await settle()
    expect((api.get as ReturnType<typeof vi.fn>).mock.calls.filter(([path]) => String(path).includes('/notes'))).toHaveLength(reads)
  })
})
