// Connection helper for `WS /api/v1/runs/{id}/events?after=<seq>` (architecture
// section 12.3). The server replays durable events after `seq`, then streams
// live durable and token events. On reconnect the helper asks for events after
// the last durable seq it delivered, so durable delivery is lossless and never
// duplicated. Token events are ephemeral and carry no seq. Auth rides on the
// same-origin session cookie. The event store itself belongs to S5.02.

export const DURABLE_EVENT_TYPES = [
  'run_created',
  'run_started',
  'step_started',
  'turn_started',
  'turn_retry',
  'turn_waiting',
  'turn_accepted',
  'turn_failed',
  'ledger_appended',
  'human_turn_awaiting',
  'intervention',
  'step_completed',
  'run_paused',
  'run_resumed',
  'run_stopped',
  'run_completed',
  'run_failed',
  'run_cancelled',
  'report_section_done',
  'report_completed',
  'source_ready',
  'source_failed',
] as const

export type DurableEventType = (typeof DURABLE_EVENT_TYPES)[number]

export interface DurableEvent {
  seq: number
  // Unknown future types are delivered as-is rather than dropped.
  type: DurableEventType | (string & {})
  [field: string]: unknown
}

export interface TokenEvent {
  type: 'token'
  turn_id: string
  [field: string]: unknown
}

export type RunEvent = DurableEvent | TokenEvent

export type ConnectionState = 'connecting' | 'open' | 'reconnecting' | 'closed' | 'unauthorized'

/** The subset of the WebSocket API the helper uses; tests pass a fake. */
export interface SocketLike {
  onopen: ((ev: Event) => unknown) | null
  onmessage: ((ev: MessageEvent) => unknown) | null
  onclose: ((ev: CloseEvent) => unknown) | null
  onerror: ((ev: Event) => unknown) | null
  close(code?: number, reason?: string): void
}

export type SocketFactory = (url: string) => SocketLike

export interface RunEventsOptions {
  /** Last durable seq already held by the caller. Defaults to 0 (full replay). */
  after?: number
  onEvent: (event: RunEvent) => void
  onState?: (state: ConnectionState) => void
  /** Called when the server closes the socket for missing or expired auth. */
  onUnauthorized?: () => void
  /** Page location used to derive ws:// or wss:// and the host. */
  location?: Pick<Location, 'protocol' | 'host'>
  socketFactory?: SocketFactory
  initialDelayMs?: number
  maxDelayMs?: number
}

export interface RunEventsConnection {
  /** Last durable seq delivered to onEvent. */
  readonly lastSeq: number
  readonly state: ConnectionState
  close(): void
}

// 1000 means the server finished the stream on purpose. 1008 (policy) and the
// application code 4401 mean auth failed; retrying would only fail again.
const NORMAL_CLOSE = 1000
const AUTH_CLOSE_CODES = new Set([1008, 4401])

export function runEventsUrl(runId: string, after: number, location: Pick<Location, 'protocol' | 'host'>): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${location.host}/api/v1/runs/${encodeURIComponent(runId)}/events?after=${after}`
}

export function isDurableEvent(event: RunEvent): event is DurableEvent {
  return typeof event.seq === 'number'
}

function parseEvent(data: unknown): RunEvent | null {
  if (typeof data !== 'string') return null
  try {
    const value: unknown = JSON.parse(data)
    if (typeof value === 'object' && value !== null && typeof (value as { type?: unknown }).type === 'string') {
      return value as RunEvent
    }
  } catch {
    // A malformed frame is skipped; the next durable event still carries its seq.
  }
  return null
}

export function connectRunEvents(runId: string, options: RunEventsOptions): RunEventsConnection {
  const location = options.location ?? window.location
  const factory = options.socketFactory ?? ((url: string) => new WebSocket(url))
  const initialDelay = options.initialDelayMs ?? 500
  const maxDelay = options.maxDelayMs ?? 10_000

  let lastSeq = options.after ?? 0
  let state: ConnectionState = 'connecting'
  let delay = initialDelay
  let socket: SocketLike | null = null
  let timer: ReturnType<typeof setTimeout> | null = null
  let stopped = false

  const setState = (next: ConnectionState) => {
    state = next
    options.onState?.(next)
  }

  const deliver = (event: RunEvent) => {
    if (isDurableEvent(event)) {
      if (event.seq <= lastSeq) return
      lastSeq = event.seq
    }
    options.onEvent(event)
  }

  const scheduleReconnect = () => {
    setState('reconnecting')
    timer = setTimeout(open, delay)
    delay = Math.min(delay * 2, maxDelay)
  }

  function open() {
    timer = null
    const ws = factory(runEventsUrl(runId, lastSeq, location))
    socket = ws
    ws.onopen = () => {
      delay = initialDelay
      setState('open')
    }
    ws.onmessage = (ev) => {
      const event = parseEvent(ev.data)
      if (event) deliver(event)
    }
    ws.onerror = () => {
      // The close event that follows decides whether to retry.
    }
    ws.onclose = (ev) => {
      if (socket !== ws) return
      socket = null
      if (stopped) return
      if (AUTH_CLOSE_CODES.has(ev.code)) {
        stopped = true
        setState('unauthorized')
        options.onUnauthorized?.()
      } else if (ev.code === NORMAL_CLOSE) {
        stopped = true
        setState('closed')
      } else {
        scheduleReconnect()
      }
    }
  }

  setState('connecting')
  open()

  return {
    get lastSeq() {
      return lastSeq
    },
    get state() {
      return state
    },
    close() {
      if (stopped) return
      stopped = true
      if (timer !== null) clearTimeout(timer)
      socket?.close(NORMAL_CLOSE)
      socket = null
      setState('closed')
    },
  }
}
