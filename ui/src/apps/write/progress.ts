// Whose move a session is on, read from its turns and your verdicts: an edit
// the writer finished waits for you until you keep it or set it aside. The
// session page reads the full turns; the list reads the server's summary.
import type { AppWaitingItem } from '../../kernel/shell/registry'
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

const SETTLED = new Set(['completed', 'complete', 'succeeded', 'success', 'ok', 'done', 'failed', 'timed_out', 'cancelled'])

/** What the writer's receipt said beyond its status, in words; null when it only restates the status. */
export function outcomeNote(outcome: string | null | undefined): string | null {
  const said = outcome?.trim()
  if (!said || SETTLED.has(said.toLowerCase())) return null
  const words = /^[a-z][a-z0-9_]*$/.test(said) ? said.replaceAll('_', ' ') : said
  return `The writer reported: ${words.charAt(0).toUpperCase()}${words.slice(1)}${/[.!?]$/.test(words) ? '' : '.'}`
}

const ANSI = new RegExp(`${String.fromCharCode(27)}\\[[0-9;]*[A-Za-z]`, 'g')
const SAY_MAX = 140

/**
 * Why a turn stopped, in one sentence: the last line the writer printed, which is
 * where a tool puts its error. `full` keeps the whole print (up to 8 KB of stderr)
 * when the sentence is only part of it.
 */
export function turnTrouble(error: string | null | undefined): { say: string; full: string | null } {
  const raw = (error ?? '').replace(ANSI, '').trim()
  if (!raw) return { say: '', full: null }
  if (/^server restarted during this turn$/i.test(raw)) return { say: 'The server restarted during this turn.', full: null }
  const lines = raw.split(/\r?\n/).map((l) => l.trim()).filter(Boolean)
  // A tool's last line often leads with its error class ('agent.errors.TargetRefused: ', 'error: '); the sentence keeps what follows.
  const last = lines.at(-1)!.replace(/^[A-Za-z_][\w.]*:\s+(?=\S)/, '')
  const cut = last.length > SAY_MAX
  const line = cut ? `${last.slice(0, SAY_MAX).replace(/\s+\S*$/, '')}…` : last
  const say = `${line.charAt(0).toUpperCase()}${line.slice(1)}${/[.!?…]$/.test(line) ? '' : '.'}`
  return { say, full: cut || lines.length > 1 || last !== lines.at(-1) ? raw : null }
}

/** A stopped turn in a sentence: you stopped it, or the writer did and why. */
export function stoppedSay(turn: { status: string; error?: string | null }): string {
  if (turn.status === 'cancelled') return 'You stopped the last turn before it changed anything.'
  return turnTrouble(turn.error).say || 'The last turn ended without an edit.'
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

/** What waits on you in a session, as the row's state and its verb. */
export function sessionAsk(p: SessionStanding): { say: string; verb: string } {
  if (p.waiting) return { say: `${plural(p.waiting, 'edit')} ${p.waiting === 1 ? 'waits' : 'wait'} for you`, verb: 'Review edits' }
  if (p.stopped) return { say: 'The writer stopped', verb: 'Ask again' }
  return { say: 'Waiting for your first instruction', verb: 'Ask for an edit' }
}

/** Yours first by kind: edits to review, then the oldest. */
export function byUrgency(a: { s: WriteSessionSummary; p: SessionStanding }, b: { s: WriteSessionSummary; p: SessionStanding }): number {
  return Number(b.p.waiting > 0) - Number(a.p.waiting > 0) || a.s.updated_at.localeCompare(b.s.updated_at)
}

/** The sessions waiting on you, as the drive bar and Home list them. */
export function sessionsWaiting(sessions: readonly WriteSessionSummary[]): AppWaitingItem[] {
  return sessions
    .map((s) => ({ s, p: sessionStanding(s) }))
    .filter((r) => r.p.lane === 'yours')
    .sort(byUrgency)
    .map(({ s, p }) => ({
      id: s.session_id,
      title: s.active_file,
      action: sessionAsk(p).verb,
      say: sessionAsk(p).say,
      to: `/write/sessions/${encodeURIComponent(s.session_id)}`,
      sourceTitle: true,
      where: s.workspace_path.split('/').filter(Boolean).at(-1) ?? null,
      since: s.updated_at,
    }))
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
