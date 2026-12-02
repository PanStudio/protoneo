// The writer's raw event stream, folded into the steps a person would name:
// what it thought, what it said, what it read, searched and edited, and how
// the turn ended. Message and turn framing is dropped; streamed fragments are
// joined into the words they spell.
import type { WriteEvent } from './store'

export type StepKind = 'status' | 'thought' | 'said' | 'tool' | 'note'

export interface WriterStep {
  /** The first event the step was folded from. */
  id: number
  at: string
  kind: StepKind
  act: string
  detail: string
  /** For a status step, the turn status it reported. */
  status?: string
  /** A tool call that failed or was refused. */
  failed?: boolean
  /** A tool call that started and has not reported back. */
  pending?: boolean
}

type Obj = Record<string, unknown>
const obj = (v: unknown): Obj => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : {})
const str = (v: unknown): string => (typeof v === 'string' ? v : '')
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)

const FRAMING = new Set(['message_start', 'message_update', 'message_end', 'turn_start', 'turn_end', 'agent_start', 'agent_end', 'tool_execution_update'])

function toolAct(name: string, args: Obj): string {
  const path = str(args.path)
  const at = path && path !== '.' ? path : ''
  const pattern = str(args.pattern)
  switch (name) {
    case 'read': return at ? `Read ${at}` : 'Read a file'
    case 'grep': return `Searched for “${pattern}”${at ? ` in ${at}` : ''}`
    case 'find': return pattern && pattern !== '**/*' ? `Looked for ${pattern}` : 'Listed the files'
    case 'ls': return at ? `Listed ${at}` : 'Listed the files'
    case 'edit': return at ? `Edited ${at}` : 'Edited a file'
    case 'write': return at ? `Wrote ${at}` : 'Wrote a file'
    default: return `Used ${name.replaceAll('_', ' ') || 'a tool'}`
  }
}

function firstLine(result: Obj): string {
  const content = Array.isArray(result.content) ? result.content : []
  return (str(obj(content[0]).text).split('\n')[0] ?? '').slice(0, 240)
}

function words(type: string): string {
  const raw = type.replaceAll('_', ' ')
  return raw.charAt(0).toUpperCase() + raw.slice(1)
}

function tally(end: Obj, calls: number): string {
  const parts: string[] = []
  if (calls) parts.push(`${calls} tool ${calls === 1 ? 'call' : 'calls'}`)
  const usage = obj(end.usage)
  const tokens = num(obj(obj(obj('total' in usage ? usage.total : usage.main).facts).totalTokens).value)
  if (tokens !== null) parts.push(`${tokens.toLocaleString('en')} tokens`)
  const ms = Date.parse(str(end.endedAt)) - Date.parse(str(end.startedAt))
  if (Number.isFinite(ms) && ms >= 0) parts.push(ms < 60_000 ? `${Math.max(1, Math.round(ms / 1000))} s` : `${Math.round(ms / 60_000)} min`)
  const blocked = Array.isArray(obj(end.safety).blockedAttempts) ? (obj(end.safety).blockedAttempts as unknown[]).length : 0
  if (blocked) parts.push(`${blocked} ${blocked === 1 ? 'attempt' : 'attempts'} refused`)
  return parts.join(' · ')
}

export function writerSteps(events: readonly WriteEvent[]): WriterStep[] {
  const steps: WriterStep[] = []
  const calls = new Map<string, WriterStep>()
  let stream: WriterStep | null = null
  let streamed = false
  const add = (event: WriteEvent, step: Omit<WriterStep, 'id' | 'at'>): WriterStep => {
    const made: WriterStep = { id: event.event_id, at: event.created_at, ...step }
    steps.push(made)
    return made
  }

  for (const event of events) {
    const body = event.body
    const type = str(body.type) || 'event'

    // The main agent streams deltas at the top level; a dispatched writer nests them in message_update.
    const update = type === 'message_update' ? obj(body.assistantMessageEvent) : body
    if (update.type === 'thinking_delta' || update.type === 'text_delta') {
      const kind = update.type === 'thinking_delta' ? 'thought' : 'said'
      if (stream?.kind !== kind) stream = add(event, { kind, act: kind === 'thought' ? 'Thought' : 'Said', detail: '' })
      stream.detail += str(update.delta)
      streamed = true
      continue
    }
    if (FRAMING.has(type) || type.startsWith('pancode_')) {
      if (type === 'message_start' || type === 'turn_start') {
        stream = null
        streamed = false
      }
      // A model that does not stream says everything at once, in the message.
      const message = obj(body.message)
      if (type === 'message_end' && !streamed && message.role === 'assistant') {
        for (const part of Array.isArray(message.content) ? message.content : []) {
          const item = obj(part)
          if (item.type === 'thinking' && str(item.thinking).trim()) add(event, { kind: 'thought', act: 'Thought', detail: str(item.thinking) })
          if (item.type === 'text' && str(item.text).trim()) add(event, { kind: 'said', act: 'Said', detail: str(item.text) })
        }
      }
      continue
    }
    stream = null

    if (type === 'write_status') {
      const status = str(body.status) || 'pending'
      add(event, { kind: 'status', act: `Turn ${status.replaceAll('_', ' ')}`, detail: '', status })
    } else if (type === 'session') {
      add(event, { kind: 'note', act: 'The writer opened its session', detail: '' })
    } else if (type === 'notice') {
      add(event, { kind: 'note', act: 'Notice', detail: str(body.text) })
    } else if (type === 'tool_execution_start') {
      const step = add(event, { kind: 'tool', act: toolAct(str(body.toolName), obj(body.args)), detail: '', pending: true })
      calls.set(str(body.toolCallId), step)
    } else if (type === 'tool_execution_end') {
      const step = calls.get(str(body.toolCallId)) ?? add(event, { kind: 'tool', act: toolAct(str(body.toolName), {}), detail: '' })
      step.pending = false
      const refused = str(body.decision) && str(body.decision) !== 'allowed'
      if (body.isError === true || refused || (str(body.outcome) && str(body.outcome) !== 'ok')) {
        step.failed = true
        step.detail = firstLine(obj(body.result)) || words(str(body.reasonCode) || str(body.outcome) || 'failed')
      }
    } else if (type === 'run_end') {
      const outcome = str(body.outcome)
      const fine = !outcome || outcome === 'succeeded'
      add(event, { kind: 'note', act: fine ? 'The writer finished' : `The writer ${outcome.replaceAll('_', ' ')}`, detail: tally(body, steps.filter((s) => s.kind === 'tool').length), failed: !fine })
    } else {
      add(event, { kind: 'note', act: words(type), detail: str(body.error) || str(body.text) || str(body.message) })
    }
  }
  return steps
}
