// What the agenda panel reads from a run: grouping, the scores behind a contested
// item, and how many debate rounds can still answer what the chair sends.
import type { components } from '../../../kernel/api/schema'
import type { Criterion, LedgerSnapshot } from '../../../kernel/run/adapters'
import type { TimelineStep } from '../../../kernel/run/feed'
import { phaseIndex } from '../chair/model'

export type AgendaItem = components['schemas']['AgendaItem']
export type AgendaView = components['schemas']['AgendaView']
export type ContinueRequest = components['schemas']['ContinueRequest']
export type AgendaKind = AgendaItem['kind']

const GROUP_LABELS: Record<AgendaKind, string> = {
  contested: 'Where the panel split',
  reject_case: 'Cases for rejection',
  weakness: 'Critical weaknesses',
  unverified: 'Quotes that failed the check',
}

export interface AgendaGroup {
  kind: AgendaKind
  label: string
  items: AgendaItem[]
}

/** Items grouped by kind, each kind where the API first lists it. */
export function groupByKind(items: readonly AgendaItem[]): AgendaGroup[] {
  const groups = new Map<AgendaKind, AgendaGroup>()
  for (const item of items) {
    const group = groups.get(item.kind) ?? { kind: item.kind, label: GROUP_LABELS[item.kind], items: [] }
    group.items.push(item)
    groups.set(item.kind, group)
  }
  return [...groups.values()]
}

export type ScoreValue = number | string | boolean | null

export interface SeatScore {
  participantId: string
  value: ScoreValue
}

export interface ContestedScores {
  seats: SeatScore[]
  min: number | undefined
  max: number | undefined
  /** Points between the outermost scores, when the scale is numeric. */
  spread: number | null
}

/** The current score of each seat on the item's criterion, in panel order (rule 7). */
export function contestedScores(item: AgendaItem, panelOrder: readonly string[], snapshot: LedgerSnapshot | null, criteria: readonly Criterion[]): ContestedScores {
  const criterionId = item.criterion_id ?? ''
  const scale = criteria.find((c) => c.criterionId === criterionId)?.scale
  const seats = panelOrder
    .filter((id) => item.speakers?.includes(id))
    .map((participantId) => ({ participantId, value: toScore(snapshot?.stances[participantId]?.[criterionId]?.value) }))
  const numbers = seats.map((s) => s.value).filter((v): v is number => typeof v === 'number')
  return {
    seats,
    min: scale?.min ?? undefined,
    max: scale?.max ?? undefined,
    spread: numbers.length > 1 ? Math.max(...numbers) - Math.min(...numbers) : null,
  }
}

function toScore(value: unknown): ScoreValue {
  return typeof value === 'number' || typeof value === 'string' || typeof value === 'boolean' ? value : null
}

const DEBATE = 'moderated_debate'
// A spec that omits a bound takes ModeratedDebateParams' default on the server.
const DEFAULT_MAX_STEPS = 4
const DEFAULT_MAX_CHAIR_STEPS = 3

export interface ProtocolPhase {
  name: string
  params: Record<string, unknown>
}

/** The phases of a run's sequence, with the parameters the run was launched with. */
export function protocolPhases(runBody: unknown): ProtocolPhase[] {
  const spec = field(runBody, 'spec')
  const phases = field(field(field(spec, 'protocol'), 'params'), 'phases')
  if (!Array.isArray(phases)) return []
  return phases.map((p) => ({ name: String(field(p, 'name') ?? ''), params: asRecord(field(p, 'params')) }))
}

function field(value: unknown, key: string): unknown {
  return typeof value === 'object' && value !== null ? (value as Record<string, unknown>)[key] : undefined
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {}
}

function bound(params: Record<string, unknown>, key: string, fallback: number): number {
  const value = params[key]
  return typeof value === 'number' ? value : fallback
}

type BudgetStep = Pick<TimelineStep, 'protocolPath' | 'turns'>

/**
 * Debate rounds left to answer what the chair sends. A scoped debate may take
 * max_steps + max_chair_steps respond steps in all, so a gate after the debate has
 * only what the debate left unspent. Null when the run has no debate to answer.
 */
export function debateRoundsLeft(phases: readonly ProtocolPhase[], steps: readonly BudgetStep[]): number | null {
  const at = phases.findIndex((p) => p.name === DEBATE)
  if (at < 0) return null
  const params = phases[at]!.params
  const cap = bound(params, 'max_steps', DEFAULT_MAX_STEPS) + bound(params, 'max_chair_steps', DEFAULT_MAX_CHAIR_STEPS)
  const spent = steps.filter((s) => phaseIndex(s.protocolPath) === at && s.turns.some((t) => t.kind === 'respond')).length
  return Math.max(0, cap - spent)
}
