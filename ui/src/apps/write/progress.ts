// Whose move a session is on, read from its turns and your verdicts: an edit
// the writer finished waits for you until you keep it or set it aside. The
// session page reads the full turns; the list reads the server's summary.
import type { TurnBrief, WriteSessionSummary, WriteTurn } from './store'

export type SessionLane = 'yours' | 'work' | 'done'

export interface SessionProgress {
  lane: SessionLane
  /** Settled turns that changed a file: the edits proposed to you. */
  edits: WriteTurn[]
  /** Edits with no verdict yet, oldest first. */
  waiting: WriteTurn[]
  /** The turn the writer is on, if any. */
  drafting: WriteTurn | null
  /** The newest turn, when it stopped without finishing. */
  stopped: WriteTurn | null
  total: number
}

/** Where a listed session stands, from its summary: counts, not turns. */
export interface SessionStanding {
  lane: SessionLane
  edits: number
  waiting: number
  drafting: TurnBrief | null
  stopped: TurnBrief | null
  total: number
}

const LIVE = new Set(['pending', 'running'])
const STOPPED = new Set(['failed', 'cancelled'])

/** The one rule: edits waiting are yours, then a turn at work, then an empty or stopped session. */
function laneOf(waiting: number, drafting: boolean, total: number, stopped: boolean): SessionLane {
  return waiting ? 'yours' : drafting ? 'work' : !total || stopped ? 'yours' : 'done'
}

export function isLive(turn: WriteTurn): boolean {
  return LIVE.has(turn.status)
}

/** A settled turn that left changes in the workspace, finished or not. */
export function proposesEdit(turn: WriteTurn): boolean {
  return !isLive(turn) && turn.changed_files.length > 0
}

export function chronological(turns: readonly WriteTurn[]): WriteTurn[] {
  return [...turns].sort((a, b) => a.created_at.localeCompare(b.created_at))
}

export function sessionProgress(turns: readonly WriteTurn[]): SessionProgress {
  const ordered = chronological(turns)
  const edits = ordered.filter(proposesEdit)
  const waiting = edits.filter((t) => !t.verdict)
  const drafting = [...ordered].reverse().find(isLive) ?? null
  const newest = ordered.at(-1) ?? null
  const stopped = newest && STOPPED.has(newest.status) && !proposesEdit(newest) ? newest : null
  return { lane: laneOf(waiting.length, !!drafting, ordered.length, !!stopped), edits, waiting, drafting, stopped, total: ordered.length }
}

export function sessionStanding(s: WriteSessionSummary): SessionStanding {
  const drafting = s.active ?? null
  const stopped = s.latest && STOPPED.has(s.latest.status) && !s.latest.changed ? s.latest : null
  return { lane: laneOf(s.waiting, !!drafting, s.turns, !!stopped), edits: s.edits, waiting: s.waiting, drafting, stopped, total: s.turns }
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`
}

/** The writer's latest step, in words, from its event stream. */
export function writerPhase(body: Record<string, unknown> | undefined): string | null {
  if (!body) return null
  const tool = typeof body.toolName === 'string' ? body.toolName.replaceAll('_', ' ') : null
  if (body.type === 'tool_execution_start' && tool) return `Using ${tool}`
  if (body.type === 'tool_execution_end' && tool) return `Finished ${tool}`
  if (body.type === 'session') return 'Opening the workspace'
  return null
}
