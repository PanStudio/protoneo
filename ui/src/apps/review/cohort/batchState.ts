// A batch's state in people words, shared by the list and its rows.
import type { StatusTone } from '../../../kernel/ui/status'
import type { Batch } from './model'

export type BatchPhase = 'running' | 'stopped' | 'done' | 'idle'

export function batchTotal(b: Batch): number {
  return Object.values(b.counts).reduce((a, n) => a + n, 0)
}

export function batchPhase(b: Batch): BatchPhase {
  if (b.running) return 'running'
  if (b.counts.failed || b.counts.stopped) return 'stopped'
  if ((b.counts.completed ?? 0) === batchTotal(b)) return 'done'
  return 'idle'
}

export const PHASE_WORDS: Record<BatchPhase, { status: string; label: string; tone: StatusTone }> = {
  running: { status: 'running', label: 'At work', tone: 'live' },
  stopped: { status: 'paused', label: 'Stopped with papers unfinished', tone: 'warn' },
  done: { status: 'completed', label: 'Done', tone: 'ok' },
  idle: { status: 'pending', label: 'Not running', tone: 'muted' },
}

/** "7 of 10 done, 1 failed". */
export function batchCount(b: Batch): string {
  const failed = b.counts.failed ? `, ${b.counts.failed} failed` : ''
  return `${b.counts.completed ?? 0} of ${batchTotal(b)} done${failed}`
}
