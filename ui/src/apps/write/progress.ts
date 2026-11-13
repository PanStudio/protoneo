// Whose move a session is on, read from its turns and your verdicts: an edit
// the writer finished waits for you until you keep it or set it aside.
import type { WriteTurn } from './store'
import { verdictOf } from './verdicts'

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

const LIVE = new Set(['pending', 'running'])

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
  const waiting = edits.filter((t) => !verdictOf(t.turn_id))
  const drafting = [...ordered].reverse().find(isLive) ?? null
  const newest = ordered.at(-1) ?? null
  const stopped = newest && (newest.status === 'failed' || newest.status === 'cancelled') && !proposesEdit(newest) ? newest : null
  const lane: SessionLane = waiting.length ? 'yours' : drafting ? 'work' : !ordered.length || stopped ? 'yours' : 'done'
  return { lane, edits, waiting, drafting, stopped, total: ordered.length }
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
