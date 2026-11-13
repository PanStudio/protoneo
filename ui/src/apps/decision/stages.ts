// Where a decision run is on its path: the panel's stops (read, argue, judge,
// vote), derived from the protocol's phases and the turns so far, then the
// record the writer drafts and the choice that is yours.
import type { TurnView } from '../../kernel/run/feed'
import type { Stage, StageState } from '../../kernel/ui/PStageRail.vue'

interface Stop {
  id: string
  label: string
  /** Turn phases that belong to this stop. */
  phases: string[]
  /** What the stop is doing, as the page's working title. */
  doing: string
}

const READ: Stop = { id: 'read', label: 'Read', phases: ['independent'], doing: 'The assessors are reading the record' }
const ARGUE: Stop = { id: 'argue', label: 'Argue', phases: ['argue'], doing: 'The panel is arguing' }
const JUDGE: Stop = { id: 'judge', label: 'Judge', phases: ['rule', 'decide', 'judge'], doing: 'The judge is weighing the arguments' }
const VOTE: Stop = { id: 'vote', label: 'Vote', phases: ['vote'], doing: 'The assessors are voting' }
const BY_PROTOCOL: Record<string, Stop[]> = { independent: [READ], adversarial: [ARGUE, JUDGE], vote: [VOTE] }

const SETTLED = new Set(['accepted', 'rejected', 'failed', 'interrupted', 'cancelled', 'skipped', 'completed'])
const LIVE_RUN = new Set(['running', 'queued', 'created', 'paused', 'awaiting_human'])

const plural = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`

export interface PanelStage extends Stage {
  doing: string
}

export function panelStages(protocolPhases: readonly string[], turns: readonly TurnView[], runStatus: string): PanelStage[] {
  const named = protocolPhases.flatMap((p) => BY_PROTOCOL[p] ?? [{ id: p, label: p.charAt(0).toUpperCase() + p.slice(1), phases: [p], doing: 'The panel is at work' }])
  const stops = named.length ? named : [READ, ARGUE, JUDGE, VOTE]
  const live = LIVE_RUN.has(runStatus)
  const stages = stops.map((stop): PanelStage => {
    const mine = turns.filter((t) => stop.phases.includes(t.phase))
    const settled = mine.filter((t) => SETTLED.has(t.status)).length
    let state: StageState
    if (mine.some((t) => t.status === 'awaiting_human')) state = 'waiting'
    else if (!mine.length) state = runStatus === 'completed' ? 'skipped' : 'queued'
    else if (settled === mine.length) state = 'done'
    else state = live ? 'running' : 'failed'
    const detail = !mine.length ? null : state === 'done' ? plural(mine.length, 'turn') : `${settled} of ${plural(mine.length, 'turn')}`
    return { id: stop.id, label: stop.label, owner: 'machine', state, detail, doing: stop.doing }
  })
  // A stopped run stops at the last stage it reached, even if its turns settled.
  if (runStatus === 'failed' || runStatus === 'cancelled') {
    const reached = stages.map((s) => s.state !== 'queued').lastIndexOf(true)
    const at = stages[Math.max(reached, 0)]
    if (at && !stages.some((s) => s.state === 'failed')) at.state = 'failed'
  }
  // A live run whose current stop has no turn yet: the next one after the last settled stop is at work.
  if (live && !stages.some((s) => s.state === 'running' || s.state === 'waiting')) {
    const next = stages.find((s) => s.state === 'queued')
    if (next && runStatus !== 'paused') next.state = 'running'
  }
  return stages
}
