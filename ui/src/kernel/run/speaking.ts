// Why a participant is speaking now, read from the ledger: the open items
// addressed to them (challenges, questions, corrections) that their turn is
// expected to answer. Pure, so the console can show it without guessing.
import { OFF_ROUTE, type LedgerEntry } from './adapters'
import type { TimelineStep } from './feed'

export interface SpeakingNow {
  turnId: string
  participantId: string
  kind: string
  phase: string
  /** Open items addressed to the speaker, newest first. */
  addressed: LedgerEntry[]
}

const ASKING = new Set(['challenge', 'question', 'correction'])

export function phaseName(step: Pick<TimelineStep, 'stepIndex' | 'protocolPath' | 'turns'>): string {
  if (step.stepIndex === OFF_ROUTE) return step.turns.length && step.turns.every((t) => t.kind === 'write') ? 'report' : 'wrap-up'
  const last = step.protocolPath.split('/').pop() ?? ''
  if (last === 'human_gate' || last.endsWith(':human_gate')) return "chair's gate"
  return (last.includes(':') ? last.slice(last.indexOf(':') + 1) : last).replace(/_/g, ' ')
}

/** A top-level phase in plain words: "human_gate" is the chair's gate. */
export function phaseWords(name: string): string {
  return name === 'human_gate' || name.endsWith(':human_gate') ? "chair's gate" : name.replace(/_/g, ' ')
}

// Phases named by what they do read as the work itself after "at work on the".
const WORK: Record<string, string> = { independent: 'independent assessments', synthesize: 'synthesis', decide: 'decision' }

/**
 * The running step and where it sits on the whole route: the steps taken so far
 * plus the protocol's phases still ahead, so the first of four phases is not
 * "step 1 of 1".
 */
export function phaseNowOf(steps: readonly TimelineStep[], ahead: number): { index: number; total: number; name: string } | null {
  const step = [...steps].reverse().find((x) => x.status === 'running')
  if (!step) return null
  const name = phaseName(step)
  return { index: steps.indexOf(step) + 1, total: steps.length + ahead, name: WORK[name] ?? name }
}

/**
 * The protocol's top-level phases the run has not reached yet, for drawing
 * the rest of the route. Steps carry "sequence/2:moderated_debate" paths; a
 * run whose steps do not say where they are shows nothing ahead.
 */
export function phasesAhead(steps: readonly TimelineStep[], phases: readonly string[]): { name: string; gate: boolean }[] {
  if (phases.length < 2) return []
  let reached = -1
  for (const step of steps) {
    const m = /^[^/]+\/(\d+):/.exec(step.protocolPath)
    if (m) reached = Math.max(reached, Number(m[1]))
  }
  if (reached < 0 && steps.length) return []
  return phases.slice(reached + 1).map((name) => ({ name: phaseWords(name), gate: name.endsWith('human_gate') }))
}

export function speakingNow(steps: readonly TimelineStep[], ledger: readonly LedgerEntry[]): SpeakingNow | null {
  for (let i = steps.length - 1; i >= 0; i--) {
    const step = steps[i]!
    const turn = [...step.turns].reverse().find((t) => t.status === 'running' || t.status === 'awaiting_human')
    if (!turn) continue
    const answered = new Set(ledger.filter((e) => e.speaker === turn.participantId).flatMap((e) => e.targets))
    const addressed = ledger
      .filter((e) => ASKING.has(e.kind) && e.addressedTo.includes(turn.participantId) && !answered.has(e.eventId) && e.valid !== false)
      .sort((a, b) => b.seq - a.seq)
    return { turnId: turn.turnId, participantId: turn.participantId, kind: turn.kind, phase: phaseName(step), addressed }
  }
  return null
}

/** Ledger seq ranges per step, for phase bands on the stance chart. */
export function phaseRanges(
  steps: readonly TimelineStep[],
  eventsByTurn: Readonly<Record<string, LedgerEntry[]>>,
  maxSeq: number,
): { label: string; from: number; to: number }[] {
  // Each band starts at its step's first event and runs to the next step's
  // first event.
  const starts = steps
    .map((step) => {
      const seqs = step.turns.flatMap((t) => (eventsByTurn[t.turnId] ?? []).map((e) => e.seq))
      return seqs.length ? { label: phaseName(step), at: Math.min(...seqs) } : null
    })
    .filter((x): x is { label: string; at: number } => x !== null)
    .sort((a, b) => a.at - b.at)
  return starts.map((s, i) => ({ label: s.label, from: i === 0 ? 0 : s.at, to: starts[i + 1]?.at ?? maxSeq }))
}

/** Citation checks across the ledger, for the verification meter. */
export function citationTally(ledger: readonly LedgerEntry[]): { verified: number; unverified: number; other: number } {
  const t = { verified: 0, unverified: 0, other: 0 }
  for (const e of ledger)
    for (const c of e.citations) {
      if (c.status === 'verified') t.verified++
      else if (c.status === 'unverified' || c.status === 'contradicted') t.unverified++
      else t.other++
    }
  return t
}
