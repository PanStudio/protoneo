// Plain words and status tones for the stages of a paper in the program queue.
import type { components } from '../../../kernel/api/schema'

export type QueueView = components['schemas']['QueueView']
export type QueueItem = components['schemas']['QueueItem']
/** The rows of every program with packets, the rows needing you, and the newest jobs. */
export type QueueOverview = components['schemas']['PapersOverview']
export type PanelDecision = components['schemas']['PanelDecision']
export type ScanReport = components['schemas']['ScanReport']
export type Stage = QueueItem['stage']

const STAGES: Record<Stage, { status: string; label: string }> = {
  preparing: { status: 'parsing', label: 'Preparing' },
  ready: { status: 'ready', label: 'Ready' },
  queued: { status: 'queued', label: 'Queued' },
  panel: { status: 'running', label: 'Panel reading' },
  agenda: { status: 'awaiting_human', label: 'Agenda waiting on you' },
  debate: { status: 'running', label: 'Debating' },
  drafting: { status: 'building', label: 'Drafting' },
  your_review: { status: 'awaiting_human', label: 'Your review' },
  exported: { status: 'completed', label: 'Exported' },
  failed: { status: 'failed', label: 'Failed' },
}

export function stageStatus(stage: Stage): { status: string; label: string } {
  return STAGES[stage]
}

/** The row's headline decision: the server orders overall merit first. */
export function headline(item: QueueItem): PanelDecision | null {
  return item.decisions[0] ?? null
}

/** The reviewer's own score on the headline criterion, if they entered one. */
export function yourScore(item: QueueItem): number | string | boolean | null {
  const id = headline(item)?.criterion_id
  const mine = item.your_scores.find((s) => s.criterion_id === id) ?? item.your_scores[0]
  return mine?.value ?? null
}

export function spreadText(d: PanelDecision | null): string | null {
  if (d === null || d.spread === null || d.spread === undefined) return null
  return `${Number.isInteger(d.spread) ? d.spread : d.spread.toFixed(1)} points`
}

/** A spread of 2 or more scale points is a disagreement worth seeing in the list. */
export function contested(d: PanelDecision | null): boolean {
  return (d?.spread ?? 0) >= 2
}
