import type { ReviewJob } from './store'

export interface ScoreComparison {
  criterionId: string
  title: string
  before: number | string | boolean | null
  after: number | string | boolean | null
}

/** Compare only criteria present in both Review jobs. Other scores have no shared scale. */
export function matchingScores(origin: ReviewJob | null, revised: ReviewJob | null): ScoreComparison[] {
  if (!origin || !revised) return []
  const later = new Map(revised.decisions.map((item) => [item.criterion_id, item]))
  return origin.decisions.flatMap((item) => {
    const next = later.get(item.criterion_id)
    return next ? [{ criterionId: item.criterion_id, title: item.title, before: item.value, after: next.value }] : []
  })
}
