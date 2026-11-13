// The runs list's tally: how many runs sit in each state, which doubles as
// the status filter. The server has no count endpoint, so counts come from the
// newest page of the unfiltered list and are kept per application while the
// list is filtered, so the tally does not empty when you pick a state.
import { reactive } from 'vue'
import type { RunInfo } from './adapters'
import type { StatusTone } from '../ui/status'

export interface TallyState {
  id: string
  label: string
  tone: StatusTone
  /** Shown only when it has runs or is the filter in use. */
  quiet?: boolean
}

export const TALLY_STATES: readonly TallyState[] = [
  // Runs paused on a turn you answer; "waiting on you" is the agenda's count.
  { id: 'awaiting_human', label: 'Await your answer', tone: 'you' },
  { id: 'running', label: 'At work', tone: 'live' },
  { id: 'paused', label: 'Paused', tone: 'warn', quiet: true },
  { id: 'completed', label: 'Completed', tone: 'ok' },
  { id: 'failed', label: 'Stopped', tone: 'bad' },
  { id: 'cancelled', label: 'Cancelled', tone: 'muted', quiet: true },
  { id: 'queued', label: 'Queued', tone: 'muted', quiet: true },
]

export interface Counts {
  byStatus: Record<string, number>
  total: number
  /** The page did not reach the oldest run, so the counts cover the newest only. */
  partial: boolean
}

export function countRuns(items: readonly RunInfo[], partial: boolean): Counts {
  const byStatus: Record<string, number> = {}
  for (const r of items) byStatus[r.status] = (byStatus[r.status] ?? 0) + 1
  return { byStatus, total: items.length, partial }
}

const kept = reactive(new Map<string, Counts>())

export function keepCounts(app: string, counts: Counts): void {
  kept.set(app, counts)
}

export function keptCounts(app: string): Counts | null {
  return kept.get(app) ?? null
}
