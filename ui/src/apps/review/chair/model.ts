// What the chair's controls read from a run: who sits where, which phase the run
// is in, what continuing a gate does next, and which items are open. All pure, so
// a page reload rebuilds the same state from REST and the replayed event stream.
import type { LedgerEntry, LedgerSnapshot, Participant } from '../../../kernel/run/adapters'
import type { TimelineStep } from '../../../kernel/run/feed'

/** The longest quote the kernel takes as a citation. */
export const MAX_QUOTE = 600

export function clipQuote(quote: string, max = MAX_QUOTE): { text: string; clipped: boolean } {
  if (quote.length <= max) return { text: quote, clipped: false }
  const cut = quote.slice(0, max + 1)
  const boundary = cut.search(/\s\S*$/)
  return { text: (boundary > 0 ? cut.slice(0, boundary) : quote.slice(0, max)).trimEnd(), clipped: true }
}

export function chairSeat(participants: readonly Participant[]): Participant | null {
  return participants.find((p) => p.kind === 'human' && (p.role.toLowerCase() === 'chair' || p.capabilities.includes('moderate'))) ?? null
}

/** The seats that debate, so the ones a chair's item can reach. */
export function panelSeats(participants: readonly Participant[]): Participant[] {
  return participants.filter((p) => p.kind !== 'human' && p.capabilities.includes('respond'))
}

/** Who can answer an interview after the run: any model seat but the clerk. */
export function askableSeats(participants: readonly Participant[]): Participant[] {
  return participants.filter((p) => p.kind !== 'human' && !p.capabilities.includes('clerk'))
}

export type StopState = 'done' | 'active' | 'waiting' | 'upcoming' | 'stopped'
export type ReportState = 'none' | 'building' | 'done' | 'failed'

export interface RailStop {
  key: string
  label: string
  gate: boolean
  state: StopState
}

const GATE = 'human_gate'
const DEBATE = 'moderated_debate'
const SYNTHESIS = 'synthesize'
const LABELS: Record<string, string> = {
  independent: 'Independent',
  [GATE]: 'Gate',
  [DEBATE]: 'Debate',
  [SYNTHESIS]: 'Synthesis',
  cross_exam: 'Cross-examination',
  adversarial: 'Adversarial debate',
  delphi: 'Delphi rounds',
  vote: 'Vote',
  aggregate: 'Aggregate',
}

function phaseLabel(name: string): string {
  const words = name.replace(/_/g, ' ')
  return LABELS[name] ?? words.charAt(0).toUpperCase() + words.slice(1)
}

/** The top-level phase a step's path sits under: "sequence/2:moderated_debate" is 2. */
export function phaseIndex(protocolPath: string): number | null {
  const match = /^[^/]+\/(\d+):/.exec(protocolPath)
  return match ? Number(match[1]) : null
}

type RailStep = Pick<TimelineStep, 'stepIndex' | 'protocolPath' | 'turns'>

/**
 * The rail's stops and their states. The newest step says where the run is, so a
 * debate the chair reopened is active again and the gate after it is upcoming again.
 */
export function phaseRail(phases: readonly string[], steps: readonly RailStep[], runStatus: string | null, report: ReportState): RailStop[] {
  const latest = [...steps].reverse().find((s) => phaseIndex(s.protocolPath) !== null) ?? null
  const reached = latest ? phaseIndex(latest.protocolPath)! : null
  const waiting = !!latest?.turns.some((t) => t.status === 'awaiting_human')
  const finished = runStatus === 'completed'
  const stopped = runStatus === 'failed' || runStatus === 'cancelled'
  const stops: RailStop[] = phases.map((name, i) => {
    let state: StopState = 'upcoming'
    if (finished || (reached !== null && i < reached)) state = 'done'
    else if (i === reached) state = stopped ? 'stopped' : waiting ? 'waiting' : 'active'
    else if (reached === null && i === 0 && runStatus === 'running') state = 'active'
    return { key: `${i}:${name}`, label: phaseLabel(name), gate: name === GATE, state }
  })
  const writing: StopState = report === 'done' ? 'done' : report === 'failed' ? 'stopped' : finished ? 'active' : 'upcoming'
  return [...stops, { key: 'report', label: 'Report', gate: false, state: writing }]
}

/** How far the run's reports have come, read from the feed's report progress. */
export function reportState(reports: readonly { status: string }[]): ReportState {
  if (!reports.length) return 'none'
  if (reports.some((r) => r.status === 'completed' || r.status === 'partial')) return 'done'
  return reports.some((r) => r.status === 'failed') ? 'failed' : 'building'
}

export interface GateAction {
  label: string
  /** Continuing sends the chair's open items back into a finished debate. */
  reopens: boolean
}

/**
 * What the gate's button does, from the gate's place in the protocol. A path not yet
 * known (the step events are still replaying) gets a button that promises nothing.
 */
export function gateAction(phases: readonly string[], gatePath: string | null, openItems: number): GateAction {
  const at = gatePath === null ? null : phaseIndex(gatePath)
  const next = at === null ? undefined : phases[at + 1]
  if (at === null || next === undefined) return { label: 'Continue', reopens: false }
  if (next === SYNTHESIS && openItems > 0 && phases.slice(0, at).includes(DEBATE)) return { label: 'Send to the panel', reopens: true }
  return { label: `Continue to ${phaseLabel(next).toLowerCase()}`, reopens: false }
}

/** The chair's own items a panelist still has to answer. */
export function chairOpenItems(snapshot: LedgerSnapshot | null, ledger: readonly LedgerEntry[], chairId: string): LedgerEntry[] {
  if (!snapshot) return []
  const open = new Set(Object.entries(snapshot.openItems).flatMap(([pid, ids]) => (pid === chairId ? [] : ids)))
  return ledger.filter((e) => e.speaker === chairId && open.has(e.eventId))
}

/** The questions panelists put to the chair and the chair has not answered. */
export function questionsForChair(snapshot: LedgerSnapshot | null, ledger: readonly LedgerEntry[], chairId: string): LedgerEntry[] {
  const ids = new Set(snapshot?.openItems[chairId] ?? [])
  return ledger.filter((e) => ids.has(e.eventId))
}

export type SeatStatus = 'speaking' | 'waiting' | 'done'

export function seatStatus(participantId: string, steps: readonly RailStep[], terminal: boolean): SeatStatus {
  const turns = steps.flatMap((s) => s.turns).filter((t) => t.participantId === participantId)
  if (turns.some((t) => t.status === 'running')) return 'speaking'
  if (terminal) return 'done'
  if (turns.some((t) => t.status === 'pending')) return 'waiting'
  return turns.some((t) => t.status === 'accepted' || t.status === 'completed') ? 'done' : 'waiting'
}
