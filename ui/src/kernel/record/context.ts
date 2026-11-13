// A record context lets any component under a run view resolve an event id to
// its ledger entry, name and color a participant, and open a cited span in
// the source pane, without threading props through every layer.
import { inject, provide, type InjectionKey } from 'vue'
import type { LedgerCitation, LedgerEntry } from '../run/adapters'
import type { Roster } from '../run/display'
import type { SeatResolver } from './seats'

export interface RecordContext {
  event(eventId: string): LedgerEntry | null
  roster: Roster
  /** Opens the cited span in the source pane, when the view has one. */
  openCitation(citation: LedgerCitation, origin?: HTMLElement | null): void
  /** Opens the event in the record explorer. */
  openEvent?(eventId: string): void
  /** Resolves a prompt span label's sequence number (s:003) to a span id. */
  spanId?(seq: number): string | null
  /** The seat a speaker's "Panelist A" meant, in that speaker's own view. */
  seat?: SeatResolver
}

const key: InjectionKey<RecordContext> = Symbol('record-context')

export function provideRecord(ctx: RecordContext): void {
  provide(key, ctx)
}

export function useRecord(): RecordContext | null {
  return inject(key, null)
}

/** Event ids in prose: "e12", "e75–e78" or "e75-e78". */
export const EVENT_REF = /\be(\d+)(?:\s*[–-]\s*e(\d+))?\b/g

/** Expands a range like e75–e78 into its ids; caps absurd ranges. */
export function expandRange(from: number, to: number | null): string[] {
  if (to === null || to < from || to - from > 50) return [`e${from}`]
  return Array.from({ length: to - from + 1 }, (_, i) => `e${from + i}`)
}

/** Span labels as models write them in prose: "s:003", "s:127-s:128", "s:127–128". */
export const SPAN_REF = /\bs:(\d{1,6})(?:\s*[–-]\s*(?:s:)?(\d{1,6}))?\b/g
