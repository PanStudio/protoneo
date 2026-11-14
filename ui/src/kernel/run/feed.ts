// Run feed: the reducer behind the run console's event store. It folds durable
// run events (architecture section 12.3) into run status, steps and turns, and
// ephemeral token frames into per-turn streams. Durable events apply strictly
// in seq order: a replayed seq is dropped, and a seq past the next expected one
// is refused as a gap so the caller can reconnect with `after=lastSeq`.
//
// The functions mutate the state in place. The store wraps the state in
// reactive(), so the same code drives the UI and runs in plain unit tests.
import type { RunEvent } from '../api/events'
import { OFF_ROUTE, type RunStatus, type TurnRow } from './adapters'

export interface FeedEvent {
  seq: number
  type: string
  data: Record<string, unknown>
  createdAt: string | null
}

export interface TokenFrame {
  type: 'token'
  turnId: string
  text: string
}

export type Frame = FeedEvent | TokenFrame

export interface StepView {
  stepIndex: number
  protocolPath: string
  asOfSeq: number | null
  turnIds: string[]
  status: string
}

export interface TurnView extends TurnRow {
  /** Seq of the turn_started event, used for ordering. */
  startedSeq: number | null
  /** "gpu to load <model>" while the node gate holds the turn's call (D-43). */
  waitingFor?: string | null
}

export interface ReportProgress {
  reportId: string
  templateId: string
  done: number
  total: number
  status: string
}

/** What a human sees for a turn awaiting them, from `human_turn_awaiting`. */
export interface HumanTask {
  turnId: string
  participantId: string
  kind: string
  instructions: string
  /** The checkpoint's name, when the protocol gives one. */
  label: string
  /** The answer contract's own instructions, in prose. */
  contract: string
  schema: Record<string, unknown> | null
}

export interface FeedState {
  lastSeq: number
  events: FeedEvent[]
  status: RunStatus | null
  stopReason: string | null
  stopDetail: string | null
  decisions: string[]
  steps: Record<number, StepView>
  turns: Record<string, TurnView>
  /** Live token text per turn; cleared when the turn finishes. */
  tokens: Record<string, string>
  /** Increments on every ledger_appended so the store can refetch. */
  ledgerVersion: number
  reports: Record<string, ReportProgress>
  humanTasks: Record<string, HumanTask>
}

export type ApplyResult = 'applied' | 'duplicate' | 'gap' | 'ignored'

export function createFeed(): FeedState {
  return {
    lastSeq: 0,
    events: [],
    status: null,
    stopReason: null,
    stopDetail: null,
    decisions: [],
    steps: {},
    turns: {},
    tokens: {},
    ledgerVersion: 0,
    reports: {},
    humanTasks: {},
  }
}

type Json = Record<string, unknown>

function obj(value: unknown): Json {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Json) : {}
}

/**
 * Accepts both wire shapes: the server's `{type: "event", seq, event_type, data}`
 * envelope and a flat `{seq, type, ...fields}` event. Token frames carry
 * `turn_id` and `text` (or `chunk`).
 */
export function normalizeFrame(raw: RunEvent | Json): Frame | null {
  const o = obj(raw)
  if (o.type === 'token') {
    const turnId = typeof o.turn_id === 'string' ? o.turn_id : ''
    const text = typeof o.text === 'string' ? o.text : typeof o.chunk === 'string' ? o.chunk : ''
    return turnId ? { type: 'token', turnId, text } : null
  }
  if (typeof o.seq !== 'number') return null
  const createdAt = typeof o.created_at === 'string' ? o.created_at : null
  if (o.type === 'event' && typeof o.event_type === 'string') {
    return { seq: o.seq, type: o.event_type, data: obj(o.data), createdAt }
  }
  if (typeof o.type !== 'string') return null
  const { seq: _seq, type: _type, created_at: _created, data, ...rest } = o
  return { seq: o.seq, type: o.type, data: Object.keys(obj(data)).length > 0 ? obj(data) : rest, createdAt }
}

const RUN_STATUS_BY_EVENT: Record<string, RunStatus> = {
  run_created: 'created',
  run_started: 'running',
  run_paused: 'paused',
  run_resumed: 'running',
  human_turn_awaiting: 'awaiting_human',
  run_completed: 'completed',
  run_failed: 'failed',
  run_cancelled: 'cancelled',
}

function text(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function count(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

function violations(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.map((v) => (typeof v === 'string' ? v : text(obj(v).message) || JSON.stringify(v)))
}

function blankTurn(turnId: string): TurnView {
  return {
    turnId,
    stepIndex: OFF_ROUTE,
    participantId: '',
    kind: '',
    phase: '',
    round: 0,
    status: 'pending',
    attempts: 0,
    modelRequested: null,
    modelServed: null,
    latencyMs: null,
    usage: {},
    error: null,
    violations: [],
    startedSeq: null,
  }
}

function turnFrom(state: FeedState, data: Json): TurnView | null {
  const turnId = text(data.turn_id)
  if (!turnId) return null
  const turn = state.turns[turnId] ?? (state.turns[turnId] = blankTurn(turnId))
  if (typeof data.step_index === 'number') turn.stepIndex = data.step_index
  if (data.participant_id) turn.participantId = text(data.participant_id)
  if (data.kind) turn.kind = text(data.kind)
  if (data.phase) turn.phase = text(data.phase)
  if (typeof data.round === 'number') turn.round = data.round
  return turn
}

function applyTurnEvent(state: FeedState, event: FeedEvent): void {
  const turn = turnFrom(state, event.data)
  if (!turn) return
  switch (event.type) {
    case 'turn_started':
      resumeOlderStream(state, turn.turnId)
      turn.status = 'running'
      turn.startedSeq ??= event.seq
      turn.attempts = Math.max(turn.attempts, 1)
      break
    case 'turn_waiting':
      // Only a live turn waits; a late event never reopens a finished one.
      if (turn.status === 'running' || turn.status === 'pending') {
        turn.waitingFor = event.data.waiting ? `${text(event.data.node)} to load ${text(event.data.model)}` : null
      }
      break
    case 'turn_retry':
      turn.status = 'running'
      turn.attempts = count(event.data.attempt, turn.attempts + 1)
      delete state.tokens[turn.turnId]
      break
    case 'human_turn_awaiting': {
      turn.status = 'awaiting_human'
      const schema = obj(event.data.schema)
      state.humanTasks[turn.turnId] = {
        turnId: turn.turnId,
        participantId: turn.participantId,
        kind: turn.kind,
        instructions: text(event.data.instructions),
        label: text(event.data.label),
        contract: text(event.data.contract),
        schema: Object.keys(schema).length > 0 ? schema : null,
      }
      break
    }
    default: {
      // turn_accepted and turn_failed carry the final record of the turn.
      turn.status = text(event.data.status) || (event.type === 'turn_accepted' ? 'accepted' : 'failed')
      turn.attempts = count(event.data.attempts, turn.attempts)
      turn.error = text(event.data.error) || null
      turn.violations = violations(event.data.violations)
      turn.waitingFor = null
      delete state.tokens[turn.turnId]
    }
  }
}

function applyStepEvent(state: FeedState, event: FeedEvent): void {
  const stepIndex = count(event.data.step_index, -1)
  if (stepIndex < 0) return
  const step = (state.steps[stepIndex] ??= { stepIndex, protocolPath: '', asOfSeq: null, turnIds: [], status: 'running' })
  if (event.type === 'step_started') {
    step.protocolPath = text(event.data.protocol_path)
    step.asOfSeq = typeof event.data.as_of_seq === 'number' ? event.data.as_of_seq : null
    step.turnIds = Array.isArray(event.data.turn_ids) ? event.data.turn_ids.map(String) : []
    step.status = 'running'
    for (const turnId of step.turnIds) {
      const turn = (state.turns[turnId] ??= blankTurn(turnId))
      turn.stepIndex = stepIndex
    }
  } else {
    step.status = text(event.data.status) || 'completed'
  }
}

/** `run_stopped` precedes the closing event and says only why; its reason names the outcome as the server's loop does. */
function stoppedAs(reason: string): RunStatus {
  return reason === 'quorum_failed' ? 'failed' : reason === 'cancelled' ? 'cancelled' : 'completed'
}

function applyRunEvent(state: FeedState, event: FeedEvent): void {
  const status = event.type === 'run_stopped' ? stoppedAs(text(event.data.reason)) : RUN_STATUS_BY_EVENT[event.type]
  if (status) state.status = status
  if (event.type === 'run_stopped' || event.type === 'run_completed' || event.type === 'run_failed') {
    state.stopReason = text(event.data.reason) || state.stopReason
    state.stopDetail = text(event.data.detail) || text(event.data.error) || state.stopDetail
    if (Array.isArray(event.data.decisions)) state.decisions = event.data.decisions.map(String)
  }
  if (TERMINAL_EVENTS.has(event.type)) state.tokens = {}
}

/**
 * The server emits run_resumed when a human answer moves a run from
 * awaiting_human back to running. Streams recorded before it did lack that
 * event, so a turn starting while no other turn waits for a human also means
 * the run is running again. On current streams run_resumed comes first and
 * this changes nothing.
 */
function resumeOlderStream(state: FeedState, startingTurnId: string): void {
  if (state.status !== 'awaiting_human') return
  if (Object.values(state.turns).some((t) => t.turnId !== startingTurnId && t.status === 'awaiting_human')) return
  state.status = 'running'
}

const TERMINAL_EVENTS = new Set(['run_completed', 'run_failed', 'run_cancelled'])

function applyReportEvent(state: FeedState, event: FeedEvent): void {
  const reportId = text(event.data.report_id)
  if (!reportId) return
  const report = (state.reports[reportId] ??= {
    reportId,
    templateId: text(event.data.template_id),
    done: 0,
    total: 0,
    status: 'building',
  })
  if (event.type === 'report_section_done') {
    report.done += 1
    report.total = count(event.data.total, report.total)
  } else {
    report.status = text(event.data.status) || 'completed'
  }
}

function applyDurable(state: FeedState, event: FeedEvent): ApplyResult {
  if (event.seq <= state.lastSeq) return 'duplicate'
  if (event.seq !== state.lastSeq + 1) return 'gap'
  state.lastSeq = event.seq
  state.events.push(event)
  if (event.type.startsWith('turn_') || event.type === 'human_turn_awaiting') applyTurnEvent(state, event)
  if (event.type.startsWith('step_')) applyStepEvent(state, event)
  if (event.type.startsWith('report_')) applyReportEvent(state, event)
  if (event.type === 'ledger_appended') state.ledgerVersion += 1
  applyRunEvent(state, event)
  return 'applied'
}

function applyToken(state: FeedState, frame: TokenFrame): ApplyResult {
  const turn = state.turns[frame.turnId]
  // Late chunks for a finished turn would resurrect a stream that is closed.
  if (turn && turn.status !== 'running' && turn.status !== 'pending') return 'ignored'
  state.tokens[frame.turnId] = (state.tokens[frame.turnId] ?? '') + frame.text
  return 'applied'
}

export function applyFrame(state: FeedState, frame: Frame): ApplyResult {
  return 'seq' in frame ? applyDurable(state, frame) : applyToken(state, frame)
}

/** Drops live token text of unfinished turns. Used when a stream reconnects,
 *  because the server resends each open turn's token tail on subscribe. */
export function resetTokens(state: FeedState): void {
  state.tokens = {}
}

/** Fills turn fields the events do not carry (models, usage, latency) from REST rows. */
export function mergeTurnRows(state: FeedState, rows: readonly TurnRow[]): void {
  for (const row of rows) {
    const turn = state.turns[row.turnId]
    if (!turn) {
      state.turns[row.turnId] = { ...row, startedSeq: null }
      continue
    }
    turn.modelRequested = row.modelRequested
    turn.modelServed = row.modelServed
    turn.latencyMs = row.latencyMs
    turn.usage = row.usage
    turn.finishedAt = row.finishedAt ?? turn.finishedAt ?? null
    if (!turn.participantId) turn.participantId = row.participantId
    if (!turn.kind) turn.kind = row.kind
    if (!turn.phase) turn.phase = row.phase
    // Events are newer than a REST read only while the turn is still open.
    if (turn.status === 'pending' || turn.startedSeq === null) {
      turn.status = row.status
      turn.attempts = row.attempts
      turn.error = row.error
      turn.violations = row.violations
    }
  }
}

export interface TimelineStep extends StepView {
  turns: TurnView[]
}

/** A run that failed or was cancelled leaves its open steps and turns
 *  "running" in the record; nothing is running, so they read as interrupted. */
export function settled(steps: TimelineStep[]): TimelineStep[] {
  const stop = (status: string) => (status === 'running' ? 'interrupted' : status)
  return steps.map((step) => ({ ...step, status: stop(step.status), turns: step.turns.map((t) => ({ ...t, status: stop(t.status) })) }))
}

// No step event frames the turns outside the protocol, so their state is theirs.
function afterStatus(turns: readonly TurnView[]): string {
  return turns.some((t) => t.status === 'running' || t.status === 'pending' || t.status === 'awaiting_human') ? 'running' : 'completed'
}

/** Steps in order, each with its turns in scheduling order. Turns known only
 *  from REST rows are attached to their step index; turns run outside the
 *  protocol (the report writer's) come last, as one step of their own. */
export function timeline(state: FeedState): TimelineStep[] {
  const byStep = new Map<number, TurnView[]>()
  for (const turn of Object.values(state.turns)) {
    const turns = byStep.get(turn.stepIndex) ?? []
    turns.push(turn)
    byStep.set(turn.stepIndex, turns)
  }
  const indices = new Set([...Object.keys(state.steps).map(Number), ...byStep.keys()])
  const last = (i: number) => (i === OFF_ROUTE ? Infinity : i)
  return [...indices]
    .sort((a, b) => last(a) - last(b))
    .map((stepIndex) => {
      const offRoute = stepIndex === OFF_ROUTE && { stepIndex, protocolPath: '', asOfSeq: null, turnIds: [], status: afterStatus(byStep.get(stepIndex) ?? []) }
      const step = offRoute || state.steps[stepIndex] || { stepIndex, protocolPath: '', asOfSeq: null, turnIds: [], status: 'unknown' }
      const order = new Map(step.turnIds.map((id, i) => [id, i]))
      const turns = (byStep.get(stepIndex) ?? []).sort(
        (a, b) => (order.get(a.turnId) ?? 1e9) - (order.get(b.turnId) ?? 1e9) || a.turnId.localeCompare(b.turnId),
      )
      return { ...step, turns }
    })
}
