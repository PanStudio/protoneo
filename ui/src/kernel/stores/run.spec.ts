import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent } from 'vue'
import type { ApiClient } from '../api/client'
import { connectRunEvents, type SocketLike } from '../api/events'
import { kernelServicesKey } from '../services'
import { useRunStore } from './run'

class FakeSocket implements SocketLike {
  onopen: SocketLike['onopen'] = null
  onmessage: SocketLike['onmessage'] = null
  onclose: SocketLike['onclose'] = null
  onerror: SocketLike['onerror'] = null
  closed = false
  constructor(readonly url: string) {}
  open() {
    this.onopen?.(new Event('open'))
  }
  send(frame: object) {
    this.onmessage?.(new MessageEvent('message', { data: JSON.stringify(frame) }))
  }
  drop(code = 1006) {
    this.onclose?.(new CloseEvent('close', { code }))
  }
  close() {
    this.closed = true
  }
}

// The server's envelope for durable events.
const durable = (seq: number, eventType: string, data: Record<string, unknown> = {}) => ({
  type: 'event',
  seq,
  event_type: eventType,
  data,
  created_at: '2026-09-25T00:00:00Z',
})
const token = (turnId: string, text: string) => ({ type: 'token', turn_id: turnId, text })

const Empty = defineComponent({ render: () => null })

const CONSOLE = '/api/v1/runs/{id}/console'

function plain(path: string): unknown {
  if (path === '/api/v1/runs/{id}') return { run_id: 'r1', status: 'running', spec: {} }
  if (path === '/api/v1/runs/{id}/state') return { seq: 0, stances: {}, cruxes: [], open_items: {} }
  if (path === '/api/v1/runs/{id}/labels') return { viewers: {} }
  return { items: [], next_cursor: null }
}

/** Each read as `parts` answers it, the console as the five parts it carries. */
function answering(parts: Record<string, unknown> = {}) {
  const part = (path: string) => (path in parts ? parts[path] : plain(path))
  return async (path: string) => {
    if (path !== CONSOLE) return part(path)
    const [run, turns, ledger, state, labels] = ['', '/turns', '/ledger', '/state', '/labels'].map((s) => part(`/api/v1/runs/{id}${s}`))
    return { run, turns, ledger, state, labels }
  }
}

function setup() {
  const sockets: FakeSocket[] = []
  const get = vi.fn(answering())
  const api = { get, post: vi.fn(async () => ({ run_id: 'r1', status: 'paused' })) } as unknown as ApiClient
  const app = createApp(Empty)
  app.provide(kernelServicesKey, { api, apps: [] })
  app.use(createPinia())
  const store = app.runWithContext(() =>
    useRunStore('r1', {
      connect: (runId, options) =>
        connectRunEvents(runId, {
          ...options,
          location: { protocol: 'http:', host: 'h' },
          initialDelayMs: 10,
          socketFactory: (url) => {
            const socket = new FakeSocket(url)
            sockets.push(socket)
            return socket
          },
        }),
    }),
  )
  const last = () => sockets[sockets.length - 1]!
  return { store, sockets, last, get, api }
}

const seqs = (store: ReturnType<typeof setup>['store']) => store.feed.events.map((e) => e.seq)

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('run event store', () => {
  it('applies events in seq order and drops duplicates', () => {
    const { store, last } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'run_started'))
    last().send(durable(2, 'step_started', { step_index: 0, protocol_path: 'sequence/0:independent', turn_ids: ['t1', 't2'] }))
    last().send(durable(2, 'step_started', { step_index: 0 }))
    last().send(durable(1, 'run_started'))
    last().send(durable(3, 'turn_started', { turn_id: 't1', participant_id: 'p_a', kind: 'assess', step_index: 0 }))

    expect(seqs(store)).toEqual([1, 2, 3])
    expect(store.runStatus).toBe('running')
    expect(store.steps).toHaveLength(1)
    expect(store.steps[0]!.turns.map((t) => [t.turnId, t.status])).toEqual([
      ['t1', 'running'],
      ['t2', 'pending'],
    ])
  })

  it('reconnects with after=lastSeq and ends with no gaps or duplicates', async () => {
    const { store, sockets, last } = setup()
    store.connect()
    expect(last().url).toBe('ws://h/api/v1/runs/r1/events?after=0')
    last().open()
    for (const seq of [1, 2, 3]) last().send(durable(seq, 'note'))
    last().drop()

    await vi.advanceTimersByTimeAsync(10)
    expect(sockets).toHaveLength(2)
    expect(last().url).toContain('after=3')
    last().open()
    // A server that replays from an earlier seq must not duplicate anything.
    for (const seq of [2, 3, 4, 5]) last().send(durable(seq, 'note'))

    expect(seqs(store)).toEqual([1, 2, 3, 4, 5])
    expect(store.feed.lastSeq).toBe(5)
  })

  it('refuses a gap and resumes from the last contiguous seq', () => {
    const { store, sockets, last } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'run_started'))
    last().send(durable(2, 'note'))
    last().send(durable(4, 'note'))

    expect(sockets[0]!.closed).toBe(true)
    expect(sockets).toHaveLength(2)
    expect(last().url).toContain('after=2')
    last().open()
    for (const seq of [3, 4, 5]) last().send(durable(seq, 'note'))
    expect(seqs(store)).toEqual([1, 2, 3, 4, 5])
  })

  it('resumes after an explicit disconnect without replaying held events', () => {
    const { store, last } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'run_started'))
    store.disconnect()
    expect(last().closed).toBe(true)
    expect(store.connection).toBe('closed')

    store.connect()
    expect(last().url).toContain('after=1')
  })

  it('accumulates tokens per turn and clears them when the turn finishes', () => {
    const { store, last } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'turn_started', { turn_id: 't1', step_index: 0 }))
    last().send(durable(2, 'turn_started', { turn_id: 't2', step_index: 0 }))
    last().send(token('t1', 'Hel'))
    last().send(token('t2', 'Other'))
    last().send(token('t1', 'lo'))
    expect(store.feed.tokens).toEqual({ t1: 'Hello', t2: 'Other' })

    last().send(durable(3, 'turn_accepted', { turn_id: 't1', status: 'accepted', attempts: 1, violations: [] }))
    last().send(durable(4, 'turn_failed', { turn_id: 't2', status: 'failed', attempts: 2, error: 'contract', violations: ['x'] }))
    expect(store.feed.tokens).toEqual({})
    // Chunks arriving after the turn finished do not reopen its stream.
    last().send(token('t1', 'late'))
    expect(store.feed.tokens).toEqual({})
    expect(store.feed.turns.t2).toMatchObject({ status: 'failed', attempts: 2, error: 'contract', violations: ['x'] })
  })

  it('restarts token text on retry and on reconnect', async () => {
    const { store, last } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'turn_started', { turn_id: 't1', step_index: 0 }))
    last().send(token('t1', 'first try'))
    last().send(durable(2, 'turn_retry', { turn_id: 't1', attempt: 2 }))
    expect(store.feed.tokens.t1).toBeUndefined()
    last().send(token('t1', 'abc'))
    last().drop()
    await vi.advanceTimersByTimeAsync(10)
    last().open()
    // The server resends the tail of the open turn.
    last().send(token('t1', 'abcdef'))
    expect(store.feed.tokens.t1).toBe('abcdef')
    expect(store.feed.turns.t1!.attempts).toBe(2)
  })

  it('refetches the ledger and state on ledger_appended', async () => {
    const { store, last, get } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'ledger_appended', { event_ids: ['e1'], from_seq: 1, to_seq: 1, turn_id: 't1' }))
    await vi.runAllTimersAsync()
    const paths = get.mock.calls.map((c) => c[0])
    expect(paths).toContain('/api/v1/runs/{id}/ledger')
    expect(paths).toContain('/api/v1/runs/{id}/state')
  })

  it('opens with the run, its turns, ledger and state in one read', async () => {
    const { store, get } = setup()
    const turn = { turn_id: 't1', participant_id: 'p_a', kind: 'assess', status: 'accepted', model_served: null, finished_at: null }
    const replies = answering({
      '/api/v1/runs/{id}/turns': { items: [turn], next_cursor: null },
      '/api/v1/runs/{id}/ledger': { items: [{ event_id: 'e2', seq: 2 }, { event_id: 'e1', seq: 1 }], next_cursor: null },
      '/api/v1/runs/{id}/state': { as_of_seq: 2, stances: {}, cruxes: [], open_items: {} },
    })
    let release!: () => void
    const held = new Promise<void>((r) => (release = r))
    get.mockImplementation(async (path: string) => {
      await held
      return replies(path)
    })
    const loading = store.load()
    expect(store.status).toBe('loading')
    expect(store.ledgerKnown).toBe(false)
    release()
    await loading

    expect(get.mock.calls.map((c) => c[0])).toEqual([CONSOLE])
    expect([store.status, store.ledgerKnown, store.run?.status]).toEqual(['ready', true, 'running'])
    expect(store.ledger.map((e) => e.seq)).toEqual([1, 2])
    expect(store.snapshot?.seq).toBe(2)
    expect(Object.keys(store.feed.turns)).toEqual(['t1'])
  })

  it('tracks run status through pause, resume and completion', () => {
    const { store, last } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'run_started'))
    last().send(durable(2, 'run_paused'))
    expect(store.runStatus).toBe('paused')
    last().send(durable(3, 'run_resumed'))
    last().send(durable(4, 'run_completed', { reason: 'converged', detail: '', decisions: ['e9'] }))
    expect(store.runStatus).toBe('completed')
    expect(store.isTerminal).toBe(true)
    expect(store.feed.stopReason).toBe('converged')
    expect(store.feed.decisions).toEqual(['e9'])
  })

  it('holds a finished run finished while the stream replays its history', async () => {
    const { store, last, get } = setup()
    get.mockImplementation(answering({ '/api/v1/runs/{id}': { run_id: 'r1', status: 'failed', spec: {} } }))
    await store.load()
    store.connect()
    last().open()
    last().send(durable(1, 'run_started'))
    expect(store.runStatus).toBe('failed')
    expect(store.isTerminal).toBe(true)
    last().send(durable(2, 'run_failed', { error: 'phase_quorum_unmet' }))
    expect(store.runStatus).toBe('failed')
  })

  it('keeps applying events that arrive after the run completes', () => {
    const { store, sockets, last } = setup()
    store.connect()
    last().open()
    last().send(durable(1, 'run_started'))
    last().send(durable(2, 'run_completed', { reason: 'converged', decisions: [] }))
    // Report writer and interview turns keep streaming on the same socket.
    last().send(durable(3, 'turn_started', { turn_id: 'tw', participant_id: 'p_writer', kind: 'write', step_index: 5 }))
    last().send(token('tw', 'Section text'))
    expect(store.feed.tokens.tw).toBe('Section text')
    last().send(durable(4, 'report_section_done', { report_id: 'rep1', template_id: 'x', total: 2, turn_id: 'tw' }))
    last().send(durable(5, 'turn_accepted', { turn_id: 'tw', status: 'accepted', attempts: 1, violations: [] }))

    expect(seqs(store)).toEqual([1, 2, 3, 4, 5])
    expect(store.runStatus).toBe('completed')
    expect(store.feed.reports.rep1).toMatchObject({ done: 1, total: 2 })
    expect(store.feed.tokens).toEqual({})
    expect(store.connection).toBe('open')
    expect(sockets).toHaveLength(1)
  })

  it('posts run actions through the API client', async () => {
    const { store, api } = setup()
    await store.control('pause')
    expect(api.post).toHaveBeenCalledWith('/api/v1/runs/{id}/pause', { path: { id: 'r1' } })
    expect(store.pendingAction).toBeNull()
  })

  it('lands the replay of an ended run at once, never showing it live', async () => {
    const { store, last, get } = setup()
    get.mockImplementation(answering({ '/api/v1/runs/{id}': { run_id: 'r1', status: 'completed', spec: {} } }))
    store.attach()
    last().open()
    last().send(durable(1, 'run_started'))
    last().send(durable(2, 'turn_started', { turn_id: 't1', participant_id: 'p_a', kind: 'assess', step_index: 0 }))
    await vi.advanceTimersByTimeAsync(0)

    expect(store.runStatus).toBe('completed')
    expect(store.landed).toBe(false)
    last().send(durable(3, 'turn_accepted', { turn_id: 't1' }))
    last().send(durable(4, 'run_completed'))
    await vi.advanceTimersByTimeAsync(100)
    expect(seqs(store)).toEqual([])
    expect(store.runStatus).toBe('completed')

    await vi.advanceTimersByTimeAsync(150)
    expect(seqs(store)).toEqual([1, 2, 3, 4])
    expect(store.landed).toBe(true)
    expect(store.steps[0]!.turns.map((t) => t.status)).toEqual(['accepted'])
  })

  it('reads nothing again when an ended run’s replay lands after its load', async () => {
    const { store, last, get } = setup()
    const chair = { turn_id: 't1', participant_id: 'p_chair', kind: 'moderate', status: 'accepted', model_served: null, finished_at: '2026-09-25T00:00:00Z' }
    get.mockImplementation(
      answering({
        '/api/v1/runs/{id}': { run_id: 'r1', status: 'completed', spec: {} },
        '/api/v1/runs/{id}/state': { as_of_seq: 2, stances: {}, cruxes: [], open_items: {} },
        '/api/v1/runs/{id}/ledger': { items: [{ event_id: 'e1', seq: 1 }, { event_id: 'e2', seq: 2 }], next_cursor: null },
        '/api/v1/runs/{id}/turns': { items: [chair], next_cursor: null },
      }),
    )
    store.attach()
    last().open()
    last().send(durable(1, 'run_started'))
    last().send(durable(2, 'turn_started', { turn_id: 't1', participant_id: 'p_chair', kind: 'moderate', step_index: 0 }))
    last().send(durable(3, 'turn_accepted', { turn_id: 't1', status: 'accepted' }))
    last().send(durable(4, 'ledger_appended', { turn_id: 't1', from_seq: 1, to_seq: 2 }))
    last().send(durable(5, 'run_completed'))
    await vi.advanceTimersByTimeAsync(300)

    expect(seqs(store)).toEqual([1, 2, 3, 4, 5])
    expect(get.mock.calls.map((c) => c[0])).toEqual([CONSOLE])
  })

  it('applies a live run’s held frames as soon as its record says it is live', async () => {
    const { store, last } = setup()
    store.attach()
    last().open()
    last().send(durable(1, 'run_started'))
    expect(seqs(store)).toEqual([])

    await vi.advanceTimersByTimeAsync(0)
    expect(seqs(store)).toEqual([1])
    last().send(durable(2, 'note'))
    expect(seqs(store)).toEqual([1, 2])
  })
})
