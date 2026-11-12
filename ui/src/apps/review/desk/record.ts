// The Record tab's lifecycle: the run's turns and ledger as one band per
// stage, each with its most consequential events and what it cost.
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { TimelineStep } from '../../../kernel/run/feed'
import { stageGroup } from './stages'

export type BandId = ReturnType<typeof stageGroup>

export interface Band {
  id: BandId
  label: string
  owner: 'machine' | 'human'
  events: LedgerEntry[]
  /** The three events that moved the record most, in ledger order. */
  top: LedgerEntry[]
  models: { name: string; turns: number }[]
  tokens: number
  /** Wall time: turns within a step run together, steps one after another. */
  seconds: number
}

const ORDER: BandId[] = ['panel', 'agenda', 'debate', 'synthesis']
const LABELS: Record<BandId, string> = { panel: 'Panel', agenda: 'Agenda', debate: 'Debate', synthesis: 'Synthesis' }
const WEIGHT: Record<string, number> = { decision: 5, note: 4, concession: 4, correction: 4, retract: 4, challenge: 3, claim: 2, evidence: 2, answer: 2, stance: 1 }

function weight(e: LedgerEntry): number {
  const missed = e.citations.some((c) => c.spanId && c.status !== 'verified' && c.status !== 'not_checked')
  return (WEIGHT[e.kind] ?? 1) + (missed ? 2 : 0) + (e.valid === false ? 1 : 0)
}

export function topEvents(events: readonly LedgerEntry[], n = 3): LedgerEntry[] {
  const picked = [...events].sort((a, b) => weight(b) - weight(a) || a.seq - b.seq).slice(0, n)
  return picked.sort((a, b) => a.seq - b.seq)
}

export function recordBands(steps: readonly TimelineStep[], ledger: readonly LedgerEntry[]): Band[] {
  const turnBand = new Map<string, BandId>()
  const bands = new Map(ORDER.map((id) => [id, { events: [] as LedgerEntry[], models: new Map<string, number>(), turns: 0, tokens: 0, seconds: 0 }]))
  for (const step of steps) {
    let longest = 0
    for (const t of step.turns) {
      const id = stageGroup(t.phase)
      const b = bands.get(id)!
      turnBand.set(t.turnId, id)
      b.turns += 1
      if (t.modelServed) b.models.set(t.modelServed, (b.models.get(t.modelServed) ?? 0) + 1)
      b.tokens += Number(t.usage.total_tokens) || 0
      longest = Math.max(longest, t.latencyMs ?? 0)
    }
    const first = step.turns[0]
    if (first) bands.get(stageGroup(first.phase))!.seconds += longest / 1000
  }
  // An event outside any turn (a system decision) belongs where the record last was.
  let last: BandId = 'panel'
  for (const e of [...ledger].sort((a, b) => a.seq - b.seq)) {
    last = (e.turnId && turnBand.get(e.turnId)) || last
    bands.get(last)!.events.push(e)
  }
  return ORDER.flatMap((id): Band[] => {
    const b = bands.get(id)!
    if (!b.events.length && !b.turns) return []
    const models = [...b.models].map(([name, turns]) => ({ name, turns })).sort((x, y) => y.turns - x.turns)
    return [{ id, label: LABELS[id], owner: id === 'agenda' ? 'human' : 'machine', events: b.events, top: topEvents(b.events), models, tokens: b.tokens, seconds: b.seconds }]
  })
}
