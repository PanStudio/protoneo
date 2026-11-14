// What the review's parts share without threading props through every field:
// the open cruxes and your rulings, a way to rule, and a way to go to a place.
import { inject, provide, type InjectionKey, type Ref } from 'vue'
import type { Criterion, LedgerEntry, LedgerSnapshot } from '../../../kernel/run/adapters'
import type { Answer, Side, Worksheet } from './api'
import type { Hint } from './checks'

export interface ReviewContext {
  sheet: Readonly<Ref<Worksheet | null>>
  rule(cruxId: string, body: { side: Side | null; note?: string; value?: Answer | null }): Promise<boolean>
  /** Scroll to an element of the review by its id and hand it focus. */
  goTo(id: string): void
  /** Scroll to an answer of the form and hand it focus. */
  goToField(fieldId: string): void
  /** The notes pencilled on an answer by the review of the review. */
  hints(fieldId: string): Hint[]
  /** Where a seat last stood on a criterion: the entry with its reasons. */
  stance(seat: string, criterionId: string): LedgerEntry | null
  criterion(criterionId: string): Criterion | null
  readonly snapshot: LedgerSnapshot | null
}

const key: InjectionKey<ReviewContext> = Symbol('review-context')

export function provideReview(ctx: ReviewContext): ReviewContext {
  provide(key, ctx)
  return ctx
}

export function useReview(): ReviewContext | null {
  return inject(key, null)
}

/** The element id of a claim crux's ruling, so an answer can point at it. */
export const claimAnchor = (eventId: string) => `ws-claim-${eventId}`
