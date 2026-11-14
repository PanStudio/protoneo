// Where this paper is and whose move it is (spec 09, path). The route's legs are
// the job's views and their stops the nine stages. The move names the one thing
// the paper waits on you for and takes you there. When the panel holds the work,
// it says what the panel is doing; when the run stopped, it says why.
import type { Move } from '../../../kernel/ui/move'
import type { Stage, StageState } from '../../../kernel/ui/PStageRail.vue'
import type { NextAction } from './stages'

export interface DeskLeg {
  id: string
  label: string
  stages: readonly Stage[]
  /** A leg with no stops is a place beside the path, the record. */
  state: StageState | 'aside'
  detail: string
  /** The detail cut to its count, for a route short of room; null when there is no shorter form. */
  brief: string | null
  /** Each stop and its state, for a screen reader. */
  spoken: string
}

export const STAGE_WORDS: Record<StageState, string> = {
  done: 'Done',
  running: 'At work',
  waiting: 'Waiting on you',
  queued: 'Not yet',
  failed: 'Stopped',
  skipped: 'Skipped',
}

const LEGS: [string, string[]][] = [
  ['paper', ['intake', 'read', 'analysis']],
  ['panel', ['panel', 'debate', 'synthesis']],
  ['agenda', ['agenda']],
  ['doc', ['review', 'export']],
]
const LABEL: Record<string, string> = { paper: 'Paper', panel: 'Panel', agenda: 'Agenda', review: 'Your review', report: 'Report' }

function legState(stages: readonly Stage[]): StageState {
  for (const s of ['failed', 'waiting', 'running'] as const) if (stages.some((x) => x.state === s)) return s
  if (stages.length && stages.every((x) => x.state === 'done' || x.state === 'skipped')) return stages.every((x) => x.state === 'skipped') ? 'skipped' : 'done'
  return 'queued'
}

/** The route's legs: the paper, the panel, the agenda, the review or report, then the record beside them. */
export function routeLegs(stages: readonly Stage[], docTab: string, events: number): DeskLeg[] {
  const legs = LEGS.map(([key, ids]): DeskLeg => {
    const id = key === 'doc' ? docTab : key
    const own = stages.filter((s) => ids.includes(s.id))
    const state = legState(own)
    const lead = own.find((s) => s.state === state)
    // Partly walked with nothing at work: say how far, not that a machine is busy.
    const walked = own.filter((s) => s.state === 'done' || s.state === 'skipped').length
    // Written, with only the file left to take whenever you like: the work is ready, not a third done.
    const ready = state === 'queued' && walked > 0 && own.every((s) => s.state === 'done' || s.state === 'skipped' || s.id === 'export')
    const word = ready ? 'Ready' : state === 'queued' && walked ? `${walked} of ${own.length} done` : STAGE_WORDS[state]
    const detail = state === 'done' || state === 'queued' || state === 'skipped' ? word : (lead?.detail ?? word)
    const count = /^\d+ of \d+/.exec(detail)?.[0] ?? null
    const spoken = own.map((s) => `${s.label}, ${STAGE_WORDS[s.state].toLowerCase()}`).join('; ')
    return { id, label: LABEL[id]!, stages: own, state, detail, brief: count !== detail ? count : null, spoken }
  })
  const record = events ? `${events} ${events === 1 ? 'event' : 'events'}` : 'The log'
  return [...legs, { id: 'record', label: 'Record', stages: [], state: 'aside', detail: record, brief: null, spoken: '' }]
}

const STEP_TAB: Record<string, string> = { agenda: 'agenda', review: 'review', export: 'review' }
const WHY: Record<string, string> = {
  agenda: 'The panel stopped at its agenda. You pick what it debates next.',
  review: 'The panel drafted every answer. Confirm or edit each to make it yours.',
  export: 'Every answer is yours. Write the form file you hand in.',
}
/** The button names the place it opens; the move's title already says what to do there. */
const GO: Record<string, string> = {
  paper: 'Open the paper',
  panel: 'Watch the panel',
  agenda: 'Open the agenda',
  review: 'Open your review',
  report: 'Open the report',
  record: 'Open the record',
}

export interface MoveInput {
  stages: readonly Stage[]
  next: NextAction | null
  /** The view open now; a move whose place is open has no button. */
  tab: string
  live: boolean
  stopped: string | null
}

export function deskMove({ stages, next, tab, live, stopped }: MoveInput): Move {
  const waitingAt = stages.findIndex((s) => s.state === 'waiting' && STEP_TAB[s.id])
  const running = stages.find((s) => s.state === 'running') ?? null
  const at = waitingAt >= 0 ? waitingAt : running ? stages.indexOf(running) : -1
  const step = at >= 0 ? `Step ${at + 1} of ${stages.length}` : null
  if (next) {
    const here = next.tab === tab
    const why = here ? 'It is on this page.' : (WHY[stages[waitingAt]?.id ?? next.tab] ?? null)
    return { state: 'waiting', step, title: next.label, why, go: here ? null : { id: next.tab, label: GO[next.tab] ?? next.label } }
  }
  if (stopped) return { state: 'blocked', step: null, title: 'The run stopped', why: stopped, go: tab === 'record' ? null : { id: 'record', label: GO.record! } }
  if (live) {
    const title = running ? `${running.label}${running.detail ? ` · ${running.detail}` : ''}` : 'The panel is working'
    return { state: 'working', step, title, why: 'Read the paper meanwhile; this page fills in as turns land.', go: tab === 'panel' ? null : { id: 'panel', label: GO.panel! } }
  }
  // A finished report not yet downloaded: nothing waits on you, but say where the file is.
  if (stages.some((s) => s.id === 'export' && s.state === 'queued') && stages.some((s) => s.id === 'review' && s.state === 'done')) {
    return { state: 'done', step: null, title: 'The report is ready', why: 'Download it from the report when you want it.', go: tab === 'report' ? null : { id: 'report', label: GO.report! } }
  }
  return { state: 'done', step: null, title: 'Every step is done', why: null, go: null }
}

/**
 * How long the run took, start to finish, in seconds. The usage's wall seconds
 * add up every turn, and turns overlap, so they say how much model time the
 * panel spent, not how long you waited. Nothing until the run has finished.
 */
export function ranFor(run: { startedAt: string | null; createdAt: string | null; finishedAt: string | null } | null | undefined): number | null {
  const from = Date.parse(run?.startedAt ?? run?.createdAt ?? '')
  const to = Date.parse(run?.finishedAt ?? '')
  return Number.isFinite(from) && Number.isFinite(to) && to > from ? (to - from) / 1000 : null
}
