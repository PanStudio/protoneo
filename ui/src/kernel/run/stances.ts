// Stance trajectories: turns stance events from the ledger into one chart
// series per participant for each criterion. The y position comes from the
// criterion scale, so numeric and ordinal criteria plot on their own range
// and labelled scales (ordinal labels, categorical options, boolean) plot on
// their level index with the labels as ticks. Free text scales have no axis.
import type { Criterion, LedgerEntry, Participant, Scale } from './adapters'

export interface StancePoint {
  seq: number
  y: number
  value: unknown
  confidence: number | null
  eventId: string
}

export interface StanceSeries {
  participantId: string
  label: string
  points: StancePoint[]
}

export interface StanceAxis {
  min: number
  max: number
  /** Tick labels by position, for labelled scales. Empty for plain numbers. */
  ticks: { y: number; label: string }[]
  /** False for categorical scales, whose positions carry no order. */
  ordered: boolean
}

export interface CriterionTrajectory {
  criterion: Criterion
  axis: StanceAxis | null
  series: StanceSeries[]
  /** Stances whose value could not be placed on the axis. */
  offScale: number
}

function labelled(labels: readonly string[], ordered: boolean): StanceAxis {
  return {
    min: 0,
    max: Math.max(labels.length - 1, 1),
    ticks: labels.map((label, y) => ({ y, label })),
    ordered,
  }
}

export function axisFor(scale: Scale): StanceAxis | null {
  switch (scale.kind) {
    case 'boolean':
      return labelled(['false', 'true'], true)
    case 'categorical':
      return scale.options.length > 0 ? labelled(scale.options, false) : null
    case 'ordinal':
      if (scale.min === null && scale.labels.length > 0) return labelled(scale.labels, true)
      break
    case 'text':
      return null
  }
  if (scale.min === null || scale.max === null) return null
  const levels = scale.kind === 'ordinal' && scale.step ? Math.round((scale.max - scale.min) / scale.step) + 1 : 0
  const ticks = levels > 0 && levels === scale.labels.length
    ? scale.labels.map((label, i) => ({ y: scale.min! + i * scale.step!, label }))
    : []
  return { min: scale.min, max: scale.max, ticks, ordered: true }
}

/** Position of a stance value on the criterion axis, or null when off-scale. */
export function positionOf(scale: Scale, value: unknown): number | null {
  switch (scale.kind) {
    case 'boolean':
      return typeof value === 'boolean' ? Number(value) : null
    case 'categorical': {
      const index = scale.options.indexOf(String(value))
      return index >= 0 ? index : null
    }
    case 'text':
      return null
    case 'ordinal':
      if (scale.min === null) {
        const index = scale.labels.indexOf(String(value))
        return index >= 0 ? index : null
      }
  }
  const n = typeof value === 'number' ? value : typeof value === 'string' && value.trim() !== '' ? Number(value) : NaN
  if (!Number.isFinite(n)) return null
  if (scale.min !== null && n < scale.min) return null
  if (scale.max !== null && n > scale.max) return null
  return n
}

export function stanceTrajectories(
  criteria: readonly Criterion[],
  participants: readonly Participant[],
  ledger: readonly LedgerEntry[],
): CriterionTrajectory[] {
  const roles = new Map(participants.map((p) => [p.participantId, p.role]))
  const stances = ledger.filter((e) => e.kind === 'stance' && e.criterionId).sort((a, b) => a.seq - b.seq)
  return criteria.map((criterion) => {
    const bySpeaker = new Map<string, StancePoint[]>()
    let offScale = 0
    for (const event of stances) {
      if (event.criterionId !== criterion.criterionId) continue
      const y = positionOf(criterion.scale, event.value)
      if (y === null) {
        offScale += 1
        continue
      }
      const points = bySpeaker.get(event.speaker) ?? []
      points.push({ seq: event.seq, y, value: event.value, confidence: event.confidence, eventId: event.eventId })
      bySpeaker.set(event.speaker, points)
    }
    // Participants keep the spec order; speakers outside the spec come last.
    const order = [...participants.map((p) => p.participantId), ...[...bySpeaker.keys()].sort()]
    const series = [...new Set(order)]
      .filter((id) => bySpeaker.has(id))
      .map((participantId) => ({
        participantId,
        label: roles.get(participantId) ?? participantId,
        points: bySpeaker.get(participantId)!,
      }))
    return { criterion, axis: axisFor(criterion.scale), series, offScale }
  })
}

/** Number of stance changes per participant across all criteria. */
export function stanceChanges(trajectories: readonly CriterionTrajectory[]): number {
  let changes = 0
  for (const t of trajectories) {
    for (const s of t.series) {
      for (let i = 1; i < s.points.length; i++) if (s.points[i]!.y !== s.points[i - 1]!.y) changes += 1
    }
  }
  return changes
}
