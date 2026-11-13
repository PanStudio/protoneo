// The one decision a page puts to you (spec 09, decision bar): whose move it
// is, what it is, why, and the button that takes you there. PRouteMove and
// PDecision draw it; runMove works it out for a run.
import type { DecisionState } from './PDecision.vue'

export interface MoveGo<Id extends string = string> {
  /** What the button does, for the page to act on. */
  id: Id
  label: string
  icon?: string
}

export interface Move<Id extends string = string> {
  state: DecisionState
  /** A word over the title ("Paused by you", "Done"). */
  eyebrow?: string
  step: string | null
  title: string
  why: string | null
  go: MoveGo<Id> | null
}

export type RunMoveGo = 'answer' | 'start' | 'resume' | 'record'

export interface RunMoveInput {
  status: string | null
  /** Turns waiting on you, with the title each one asks. */
  waiting: readonly { title: string; step: string | null }[]
  phaseNow: { index: number; total: number; name: string } | null
  /** "In step 2, moderated debate" for a run that stopped mid-way. */
  stoppedAt: string
  /** How the run's status reads in people words (a run's display words fit). */
  words: { label?: string; sentence?: string }
  turns: number
  quotes: { verified: number; checked: number }
  /** What the stop reason adds to a finished run ("all seats agreed"). */
  completedNote: string
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/** A run's move: a turn waiting on you first, then the run's own state. Null before the run loads. */
export function runMove(x: RunMoveInput): Move<RunMoveGo> | null {
  if (!x.status) return null
  const step = x.phaseNow ? `Step ${x.phaseNow.index} of ${x.phaseNow.total}` : null
  if (x.waiting.length) {
    const one = x.waiting.length === 1 ? x.waiting[0]! : null
    return {
      state: 'waiting',
      step: one?.step ?? step,
      title: one ? one.title : `Answer ${plural(x.waiting.length, 'turn')} waiting on you`,
      why: 'The run holds here until you answer. Nothing moves on without you.',
      go: { id: 'answer', label: one ? 'Answer' : 'Answer the first' },
    }
  }
  if (x.status === 'created') {
    return { state: 'waiting', step: null, title: 'Start the run when you are ready', why: 'The seats are set. Nothing runs until you start it.', go: { id: 'start', label: 'Start run' } }
  }
  if (x.status === 'paused') {
    return { state: 'waiting', eyebrow: 'Paused by you', step, title: 'Resume the run when you are ready', why: 'The seats hold where they were. Everything so far is kept below.', go: { id: 'resume', label: 'Resume run' } }
  }
  if (x.status === 'running' || x.status === 'queued') {
    return {
      state: 'working',
      step,
      title: x.phaseNow?.name ? `The panel is at work on the ${x.phaseNow.name}` : x.status === 'queued' ? 'The run is waiting for a free seat' : 'The panel is at work',
      why: 'Turns arrive below as each seat answers. You can steer the panel or pause the run at any time.',
      go: null,
    }
  }
  if (x.status === 'completed') {
    const quotes = x.quotes.checked ? `, ${x.quotes.verified} of ${plural(x.quotes.checked, 'quote')} match the source` : ''
    const note = x.completedNote ? `${x.completedNote.replace(/\.$/, '')}. ` : ''
    return {
      state: 'done',
      eyebrow: 'Done',
      step: null,
      title: `${plural(x.turns, 'turn')} came back${quotes}`,
      why: `${note}What the panel concluded is pencil: it is yours to keep, change or set aside.`,
      go: { id: 'record', label: 'Read the ledger' },
    }
  }
  return {
    state: 'blocked',
    step: x.stoppedAt || null,
    title: x.words.sentence ?? x.words.label ?? 'The run stopped on an error.',
    why: 'Everything recorded before it is kept below.',
    go: { id: 'record', label: 'Read the ledger' },
  }
}
