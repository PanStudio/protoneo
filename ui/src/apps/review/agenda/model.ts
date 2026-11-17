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
  weakness: 'Concerns a score rests on',
  strength: 'Strengths a score rests on',
  reject_case: 'Cases for rejection',
  unverified: 'Claims their quotes do not hold',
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

const NAMED = /^(?:Case for rejection|Critical weakness|Decisive concern|Decisive strength|Quote failed the check|Number not in the quote): /
// A sentence ends at . ! or ? before a capital or an opening mark, so "e.g., 31.4×" stays whole.
const SENTENCE_END = /(?<=[.!?])\s+(?=[A-Z“"‘'([])/
const LONG = 200

/** An item's headline, the rest of its claim, and why it is on the agenda when the API says. */
export interface AgendaHeadline {
  title: string
  more: string | null
  why: string | null
}

/**
 * An item's title in its own words: without the kind its card already names, and,
 * where the API clipped it, the first whole sentence of the claim instead, with
 * the rest following. `full` is the claim as the record holds it.
 */
export function agendaHeadline(item: AgendaItem, full?: string | null): AgendaHeadline {
  const plain = (s: string) => s.split(/\s+/).filter(Boolean).join(' ')
  const title = item.title.replace(NAMED, '')
  const why = item.detail && !title.includes(item.detail) ? item.detail : null
  if (!title.endsWith('…')) return { title, more: null, why }
  const stem = title.slice(0, -1)
  const fromDetail = !!item.detail && plain(item.detail).startsWith(stem)
  const whole = fromDetail ? plain(item.detail!) : full && plain(full).startsWith(stem) ? plain(full) : null
  if (!whole) return { title, more: null, why }
  const [first = whole, ...rest] = whole.split(SENTENCE_END)
  // A sentence too long to head a card breaks at its colon; the rest leads what follows.
  const colon = first.length > LONG ? first.indexOf(': ', 60) : -1
  if (colon > 0) rest.unshift(first.slice(colon + 2))
  return { title: colon > 0 ? first.slice(0, colon + 1) : first, more: rest.join(' ') || null, why: fromDetail ? null : why }
}
