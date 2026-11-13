// One crux as the card shows it (spec 08, section 6): its state, the scores as
// camps on the criterion's scale, and the two sides with one reason each.
import type { LedgerCitation, LedgerEntry } from '../../../kernel/run/adapters'
import { seriesIndex, type Roster } from '../../../kernel/run/display'
import { unsupportedNumbers } from '../../../kernel/record/verify'
import type { StripValue } from '../../../kernel/ui/PScoreStrip.vue'
import type { DeskCrux } from './layers'
import { cruxCamps, type FactInputs } from './passage'

export type CruxState = 'open' | 'agenda' | 'settled' | 'left'

export interface CruxSide {
  eventId: string
  speaker: string
  text: string
  citation: LedgerCitation | null
  /** Numbers the event states that its quotes do not contain. */
  numbers: string[]
}

export interface CruxView {
  state: CruxState
  values: StripValue[]
  min: number
  max: number
  median: number | null
  spread: number | null
  /** Column titles: a claim holds or is disputed, a score is higher or lower. */
  sides: [string, string]
  holds: CruxSide[]
  disputes: CruxSide[]
  /** The event of the last seat that moved, for a settled crux. */
  movedBy: string | null
}

const AGAINST = new Set(['challenge', 'correction', 'retract'])
const FOR = new Set(['claim', 'evidence', 'support', 'concession', 'answer'])
const PER_SIDE = 3

function median(values: readonly number[]): number | null {
  if (!values.length) return null
  const s = [...values].sort((a, b) => a - b)
  const mid = Math.floor(s.length / 2)
  return s.length % 2 ? s[mid]! : (s[mid - 1]! + s[mid]!) / 2
}

function side(event: LedgerEntry): CruxSide {
  const citation = event.citations.find((c) => c.spanId && c.quote) ?? null
  return { eventId: event.eventId, speaker: event.speaker, text: event.text, citation, numbers: unsupportedNumbers(event.ext) }
}

export function cruxView(crux: DeskCrux, input: FactInputs, who: Roster | null, state: CruxState): CruxView {
  const camps = cruxCamps(crux.criterionId, input).filter((c) => typeof c.value === 'number')
  const nums = camps.map((c) => c.value as number)
  const ids = who?.ids ?? []
  const values = camps.map((c) => ({ who: who?.short(c.participantId) ?? c.participantId, value: c.value as number, series: seriesIndex(ids.indexOf(c.participantId)) }))
  const byId = new Map(input.ledger.map((e) => [e.eventId, e]))
  const events = crux.events.map((id) => byId.get(id)).filter((e): e is LedgerEntry => !!e && e.valid !== false)
  let holds: CruxSide[]
  let disputes: CruxSide[]
  let sides: [string, string] = ['Holds', 'Disputes']
  if (crux.criterionId && nums.length > 1) {
    // A split score: the higher camp against the lower, each seat's stance as its reason.
    const mid = (Math.max(...nums) + Math.min(...nums)) / 2
    const stance = events.filter((e) => e.kind === 'stance' && typeof e.value === 'number')
    holds = stance.filter((e) => (e.value as number) > mid).map(side)
    disputes = stance.filter((e) => (e.value as number) <= mid).map(side)
    sides = ['Scores higher', 'Scores lower']
  } else {
    holds = events.filter((e) => FOR.has(e.kind)).map(side)
    disputes = events.filter((e) => AGAINST.has(e.kind)).map(side)
  }
  return {
    state,
    values,
    min: camps[0]?.min ?? 1,
    max: camps[0]?.max ?? 5,
    median: median(nums),
    spread: nums.length > 1 ? Math.max(...nums) - Math.min(...nums) : null,
    sides,
    holds: holds.slice(0, PER_SIDE),
    disputes: disputes.slice(0, PER_SIDE),
    movedBy: state === 'settled' ? (events.at(-1)?.eventId ?? null) : null,
  }
}
