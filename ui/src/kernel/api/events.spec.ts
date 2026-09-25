import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { connectRunEvents, runEventsUrl, type ConnectionState, type RunEvent, type SocketLike } from './events'

class FakeSocket implements SocketLike {
  onopen: SocketLike['onopen'] = null
  onmessage: SocketLike['onmessage'] = null
  onclose: SocketLike['onclose'] = null
  onerror: SocketLike['onerror'] = null
  closedWith: number | undefined
  constructor(readonly url: string) {}
  open() {
    this.onopen?.(new Event('open'))
  }
  send(event: object) {
    this.onmessage?.(new MessageEvent('message', { data: JSON.stringify(event) }))
  }
  drop(code: number) {
    this.onclose?.(new CloseEvent('close', { code }))
  }
  close(code?: number) {
    this.closedWith = code
  }
}

const location = { protocol: 'http:', host: '127.0.0.1:5002' }

function connect(after = 0) {
  const sockets: FakeSocket[] = []
  const events: RunEvent[] = []
  const states: ConnectionState[] = []
  const onUnauthorized = vi.fn()
  const conn = connectRunEvents('run 1', {
    after,
    location,
    onEvent: (e) => events.push(e),
    onState: (s) => states.push(s),
    onUnauthorized,
    socketFactory: (url) => {
      const socket = new FakeSocket(url)
      sockets.push(socket)
      return socket
    },
    initialDelayMs: 100,
    maxDelayMs: 400,
  })
  return { conn, sockets, events, states, onUnauthorized }
}

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('connectRunEvents', () => {
  it('builds ws and wss URLs', () => {
    expect(runEventsUrl('r/1', 7, location)).toBe('ws://127.0.0.1:5002/api/v1/runs/r%2F1/events?after=7')
    expect(runEventsUrl('r', 0, { protocol: 'https:', host: 'h' })).toBe('wss://h/api/v1/runs/r/events?after=0')
  })

  it('reconnects after the last durable seq and drops replayed duplicates', () => {
    const { conn, sockets, events, states } = connect(3)
    expect(sockets[0]?.url).toContain('after=3')
    sockets[0]?.open()
    sockets[0]?.send({ seq: 4, type: 'turn_started' })
    sockets[0]?.send({ type: 'token', turn_id: 't1', text: 'Hel' })
    sockets[0]?.send({ seq: 5, type: 'turn_accepted' })
    sockets[0]?.drop(1006)

    expect(states.at(-1)).toBe('reconnecting')
    vi.advanceTimersByTime(100)
    expect(sockets[1]?.url).toContain('after=5')
    sockets[1]?.open()
    sockets[1]?.send({ seq: 5, type: 'turn_accepted' })
    sockets[1]?.send({ seq: 6, type: 'run_completed' })

    expect(events.map((e) => e.seq ?? e.type)).toEqual([4, 'token', 5, 6])
    expect(conn.lastSeq).toBe(6)
    expect(conn.state).toBe('open')
  })

  it('backs off exponentially up to the maximum', () => {
    const { sockets } = connect()
    sockets[0]?.drop(1006)
    vi.advanceTimersByTime(100)
    sockets[1]?.drop(1006)
    vi.advanceTimersByTime(199)
    expect(sockets).toHaveLength(2)
    vi.advanceTimersByTime(1)
    sockets[2]?.drop(1006)
    vi.advanceTimersByTime(400)
    sockets[3]?.drop(1006)
    vi.advanceTimersByTime(400)
    expect(sockets).toHaveLength(5)
  })

  it('stops on auth failure and on a normal server close', () => {
    const auth = connect()
    auth.sockets[0]?.drop(4401)
    vi.advanceTimersByTime(10_000)
    expect(auth.sockets).toHaveLength(1)
    expect(auth.conn.state).toBe('unauthorized')
    expect(auth.onUnauthorized).toHaveBeenCalledTimes(1)

    const done = connect()
    done.sockets[0]?.drop(1000)
    vi.advanceTimersByTime(10_000)
    expect(done.sockets).toHaveLength(1)
    expect(done.conn.state).toBe('closed')
  })

  it('close() cancels a pending reconnect and closes the socket', () => {
    const first = connect()
    first.sockets[0]?.open()
    first.conn.close()
    expect(first.sockets[0]?.closedWith).toBe(1000)

    const pending = connect()
    pending.sockets[0]?.drop(1006)
    pending.conn.close()
    vi.advanceTimersByTime(10_000)
    expect(pending.sockets).toHaveLength(1)
    expect(pending.conn.state).toBe('closed')
  })
})
