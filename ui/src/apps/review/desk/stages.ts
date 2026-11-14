// The nine stages of a paper (spec 08, section 7) read from the job, the run's
// turns and the worksheet, and the one next action they ask of the reviewer.
import type { Stage, StageState } from '../../../kernel/ui/PStageRail.vue'

export interface StageTurn {
  phase: string
  status: string
  participantId: string
  stepIndex?: number
}

export interface SheetState {
  status: 'draft' | 'ready' | 'exported'
  mine: number
  required: number
}

export interface StageInput {
  runStatus: string | null
  stopReason: string | null
  turns: readonly StageTurn[]
  reportBuilding: boolean
  reportReady: boolean
  reviewer: boolean
  sheet: SheetState | null
  /** An author's report has been exported from this browser. */
  reportExported?: boolean
  /** Which of the protocol's gates holds the run, when it has more than one. */
  gate?: { at: number; of: number } | null
}

export interface NextAction {
  label: string
  tab: string
}

type Group = 'panel' | 'agenda' | 'debate' | 'synthesis'

const DONE = new Set(['accepted', 'completed', 'skipped'])
const FAILED = new Set(['failed', 'rejected', 'cancelled'])

export function stageGroup(phase: string): Group {
  if (phase === 'gate') return 'agenda'
  if (phase.includes('debate') || phase.includes('rebut') || phase.includes('respond')) return 'debate'
  if (phase.includes('synth') || phase.includes('report')) return 'synthesis'
  return 'panel'
}

function groupState(turns: readonly StageTurn[]): StageState {
  if (turns.some((t) => FAILED.has(t.status))) return 'failed'
  if (turns.some((t) => t.status === 'awaiting_human')) return 'waiting'
  return turns.every((t) => DONE.has(t.status)) ? 'done' : 'running'
}

// A seat whose turn failed gets one fresh turn in a later step; its latest turn is its state.
function latestPerSeat(turns: readonly StageTurn[]): StageTurn[] {
  const latest = new Map<string, StageTurn>()
  for (const t of turns) {
    const seen = latest.get(t.participantId)
    if (!seen || (t.stepIndex ?? 0) >= (seen.stepIndex ?? 0)) latest.set(t.participantId, t)
  }
  return [...latest.values()]
}

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`
}

function machineStages(input: StageInput): Record<Group, Stage> {
  const order: Group[] = ['panel', 'agenda', 'debate', 'synthesis']
  const by = new Map<Group, StageTurn[]>(order.map((g) => [g, []]))
  // A question put to the panel afterwards is not a stage of its work; one that fails stops nothing.
  for (const t of input.turns) if (t.phase !== 'probe') by.get(stageGroup(t.phase))!.push(t)
  const terminal = ['completed', 'failed', 'cancelled'].includes(input.runStatus ?? '')
  const lastSeen = Math.max(-1, ...order.map((g, i) => (by.get(g)!.length ? i : -1)))
  const out = {} as Record<Group, Stage>
  order.forEach((g, i) => {
    const turns = g === 'panel' ? latestPerSeat(by.get(g)!) : by.get(g)!
    let state: StageState = turns.length ? groupState(turns) : i < lastSeen || (terminal && input.runStatus === 'completed') ? 'skipped' : 'queued'
    if (state === 'running' && terminal && input.runStatus !== 'completed') state = 'failed'
    let detail: string | null = null
    if (g === 'panel' && turns.length) {
      const seats = new Set(turns.map((t) => t.participantId))
      const done = new Set(turns.filter((t) => DONE.has(t.status)).map((t) => t.participantId))
      detail = state === 'running' ? `${done.size} of ${seats.size} seats` : plural(seats.size, 'seat')
    } else if (g === 'debate' && turns.length) detail = plural(turns.length, 'turn')
    else if (g === 'agenda' && state === 'waiting') detail = input.gate && input.gate.of > 1 ? `Agenda ${input.gate.at} of ${input.gate.of} · waiting for you` : 'Waiting for you'
    if (g === 'synthesis' && input.reportBuilding) {
      state = 'running'
      detail = 'Writing the draft'
    } else if (g === 'synthesis' && state === 'done' && input.reportReady) detail = 'Draft ready'
    if (state === 'failed') detail = input.stopReason ?? 'Stopped'
    out[g] = { id: g, label: { panel: 'Panel', agenda: 'Agenda', debate: 'Debate', synthesis: 'Synthesis' }[g], owner: g === 'agenda' ? 'human' : 'machine', state, detail }
  })
  return out
}

function reviewStages(input: StageInput, synthesisDone: boolean): [Stage, Stage] {
  const sheet = input.sheet
  if (!input.reviewer) {
    const yours: StageState = input.reportReady ? 'done' : synthesisDone ? 'waiting' : 'queued'
    const exported = yours === 'done' && !!input.reportExported
    return [
      { id: 'review', label: 'Report', owner: 'machine', state: yours, detail: yours === 'done' ? 'Written' : null },
      { id: 'export', label: 'Download', owner: 'human', state: exported ? 'done' : 'queued', detail: exported ? 'File written' : yours === 'done' ? 'When you want it' : null },
    ]
  }
  const ready = !!sheet && sheet.required > 0 && sheet.mine >= sheet.required
  const yours: StageState = !synthesisDone || !sheet ? 'queued' : ready ? 'done' : 'waiting'
  const exported: StageState = sheet?.status === 'exported' ? 'done' : yours === 'done' ? 'waiting' : 'queued'
  return [
    { id: 'review', label: 'Your review', owner: 'human', state: yours, detail: sheet && synthesisDone ? `${sheet.mine} of ${sheet.required} answers are yours` : null },
    { id: 'export', label: 'Export', owner: 'human', state: exported, detail: exported === 'done' ? 'File written' : exported === 'waiting' ? 'Waiting for you' : null },
  ]
}

export function jobStages(input: StageInput): Stage[] {
  const started = input.runStatus !== null && input.runStatus !== 'created'
  const m = machineStages(input)
  const synthesisDone = input.runStatus === 'completed' && !input.reportBuilding && m.synthesis.state !== 'running'
  const [yours, exported] = reviewStages(input, synthesisDone)
  return [
    { id: 'intake', label: 'Intake', owner: 'human', state: 'done' },
    { id: 'read', label: 'Read', owner: 'machine', state: 'done' },
    { id: 'analysis', label: 'Analysis', owner: 'machine', state: started ? 'done' : 'queued' },
    m.panel,
    m.agenda,
    m.debate,
    m.synthesis,
    yours,
    exported,
  ]
}

/** The one primary action of the page, phrased like the queue row and the rail. */
export function nextAction(stages: readonly Stage[], sheet: SheetState | null): NextAction | null {
  const state = (id: string) => stages.find((s) => s.id === id)?.state
  if (state('agenda') === 'waiting') return { label: 'Pick the agenda', tab: 'agenda' }
  if (state('review') === 'waiting' && sheet) {
    const left = Math.max(sheet.required - sheet.mine, 0)
    return { label: `Confirm ${plural(left, 'answer')}`, tab: 'review' }
  }
  if (state('export') === 'waiting') return { label: 'Export the form', tab: 'review' }
  return null
}
