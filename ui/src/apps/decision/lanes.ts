// Whose move a decision run is. A panel that waits on an answer or was paused
// is yours; a finished panel is yours until you choose an option; a failed or
// cancelled one stopped; anything else is still with the panel.
import type { RunInfo } from '../../kernel/run/adapters'
import { optionLabels } from './api'
import type { Choice } from './store'

export type DecisionLane = 'yours' | 'work' | 'decided' | 'stopped'

export function decisionLane(r: RunInfo, chosen: Choice | null): DecisionLane {
  if (r.status === 'awaiting_human' || r.status === 'paused') return 'yours'
  if (r.status === 'completed') return chosen ? 'decided' : 'yours'
  if (r.status === 'failed' || r.status === 'cancelled') return 'stopped'
  return 'work'
}

/** What a run of yours waits on you for, and the verb that takes it. */
export function decisionAsk(r: RunInfo): { say: string; verb: string } {
  if (r.status === 'awaiting_human') return { say: 'The panel waits on your answer', verb: 'Answer the panel' }
  if (r.status === 'paused') return { say: 'You paused the panel', verb: 'Open' }
  return { say: 'The panel has proposed; the choice is yours', verb: 'Choose the option' }
}

/** The option you chose for a run, in words, or '' when you have not. */
export function decisionChosen(r: RunInfo, c: Choice | null): string {
  if (!c) return ''
  const label = optionLabels(r.meta)[c.option]
  return `You chose ${c.option}${label ? `, ${label}` : ''}`
}

/** Yours first: answers (the panel holds for them), then choices, oldest first. */
export function byUrgency(a: RunInfo, b: RunInfo): number {
  return Number(b.status === 'awaiting_human') - Number(a.status === 'awaiting_human') || (a.createdAt ?? '').localeCompare(b.createdAt ?? '')
}
