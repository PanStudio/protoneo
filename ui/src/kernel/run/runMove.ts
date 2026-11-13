// The run page's one decision (spec 09, decision bar): what the run means for
// you right now. A turn waiting on you is your move; a live run is the
// machines'; a stop names the reason; a finished run gives its count and the
// next step.
import type { DecisionState } from '../ui/PDecision.vue'
import type { RunWords } from './display'

export type RunMoveAct = 'answer' | 'start' | 'resume' | 'record'

export interface RunMove {
  state: DecisionState
  eyebrow?: string
  step: string | null
  title: string
  why: string
  act: { label: string; to: RunMoveAct } | null
}

export interface RunMoveInput {
  status: string | null
  /** Turns waiting on you, with the title each one asks. */
  waiting: readonly { title: string; step: string | null }[]
  phaseNow: { index: number; total: number; name: string } | null
  /** "In step 2, moderated debate" for a run that stopped mid-way. */
  stoppedAt: string
  words: RunWords
  turns: number
  quotes: { verified: number; checked: number }
  /** What the stop reason adds to a finished run ("all seats agreed"). */
  completedNote: string
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

export function runMove(x: RunMoveInput): RunMove | null {
  if (!x.status) return null
  const step = x.phaseNow ? `Step ${x.phaseNow.index} of ${x.phaseNow.total}` : null
  if (x.waiting.length) {
    const one = x.waiting.length === 1 ? x.waiting[0]! : null
    return {
      state: 'waiting',
      step: one?.step ?? step,
      title: one ? one.title : `Answer ${plural(x.waiting.length, 'turn')} waiting on you`,
      why: 'The run holds here until you answer. Nothing moves on without you.',
      act: { label: one ? 'Answer' : 'Answer the first', to: 'answer' },
    }
  }
  if (x.status === 'created') {
    return { state: 'waiting', step: null, title: 'Start the run when you are ready', why: 'The seats are set. Nothing runs until you start it.', act: { label: 'Start run', to: 'start' } }
  }
  if (x.status === 'paused') {
    return { state: 'waiting', eyebrow: 'Paused by you', step, title: 'Resume the run when you are ready', why: 'The seats hold where they were. Everything so far is kept below.', act: { label: 'Resume run', to: 'resume' } }
  }
  if (x.status === 'running' || x.status === 'queued') {
    return {
      state: 'working',
      step,
      title: x.phaseNow?.name ? `The panel is at work on the ${x.phaseNow.name}` : x.status === 'queued' ? 'The run is waiting for a free seat' : 'The panel is at work',
      why: 'Turns arrive below as each seat answers. You can steer the panel or pause the run at any time.',
      act: null,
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
      act: { label: 'Read the ledger', to: 'record' },
    }
  }
  return {
    state: 'blocked',
    step: x.stoppedAt || null,
    title: x.words.sentence ?? x.words.label ?? 'The run stopped on an error.',
    why: 'Everything recorded before it is kept below.',
    act: { label: 'Read the ledger', to: 'record' },
  }
}
