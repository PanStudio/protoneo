// The Panel tab as data: one row per seat (model, turns, tokens, how its
// quotes checked out) and one score strip per criterion with every seat on it.
import type { Criterion, LedgerCitation, LedgerEntry, LedgerSnapshot, Participant, TurnRow } from '../../../kernel/run/adapters'
import { seriesIndex, type Roster } from '../../../kernel/run/display'
import { citationSummary, unsupportedNumbers, type CitationSummary } from '../../../kernel/record/verify'
import type { StripValue } from '../../../kernel/ui/PScoreStrip.vue'

/** The panelists: every model seat that assesses or debates, not the synthesizer or a clerk. */
export function boardSeats(participants: readonly Participant[]): Participant[] {
  return participants.filter((p) => p.kind !== 'human' && (p.capabilities.includes('assess') || p.capabilities.includes('respond')))
}

export interface SeatRow {
  id: string
  role: string
  model: string | null
  turns: number
  tokens: number
  quotes: CitationSummary
  /** Up to two quotes: any that did not match come first (rule 6). */
  cites: { eventId: string; citation: LedgerCitation; numbers: string[] }[]
}

export interface CriterionStrip {
  criterionId: string
  title: string
  min: number
  max: number
  values: StripValue[]
  median: number | null
  spread: number | null
}

function mostCommon(values: readonly string[]): string | null {
  const n = new Map<string, number>()
  for (const v of values) n.set(v, (n.get(v) ?? 0) + 1)
  return [...n].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null
}

export function seatRows(seats: readonly Participant[], turns: readonly TurnRow[], ledger: readonly LedgerEntry[]): SeatRow[] {
  return seats.map((p) => {
    const own = turns.filter((t) => t.participantId === p.participantId)
    const quoted = ledger
      .filter((e) => e.speaker === p.participantId && e.valid !== false)
      .flatMap((e) => e.citations.filter((c) => c.spanId && c.quote).map((citation) => ({ eventId: e.eventId, citation, numbers: unsupportedNumbers(e.ext) })))
    const missed = quoted.filter((q) => q.numbers.length || (q.citation.status !== 'verified' && q.citation.status !== 'not_checked'))
    return {
      id: p.participantId,
      role: p.role,
      model: mostCommon(own.flatMap((t) => (t.modelServed ? [t.modelServed] : []))) ?? p.model,
      turns: own.length,
      tokens: own.reduce((sum, t) => sum + (Number(t.usage.total_tokens) || 0), 0),
      quotes: citationSummary(quoted.map((q) => q.citation.status), 'paper'),
      cites: [...new Map([...missed, ...quoted].map((q) => [q.citation.quote, q])).values()].slice(0, 2),
    }
  })
}

function median(values: readonly number[]): number | null {
  if (!values.length) return null
  const s = [...values].sort((a, b) => a - b)
  const mid = Math.floor(s.length / 2)
  return s.length % 2 ? s[mid]! : (s[mid - 1]! + s[mid]!) / 2
}

export function criterionStrips(criteria: readonly Criterion[], snapshot: LedgerSnapshot | null, who: Roster): CriterionStrip[] {
  return criteria.flatMap((c): CriterionStrip[] => {
    const levels = c.scale.labels.length || c.scale.options.length
    const values = Object.entries(snapshot?.stances ?? {}).flatMap(([id, row]) => {
      const value = row[c.criterionId]?.value
      return typeof value === 'number' ? [{ who: who.short(id), value, series: seriesIndex(who.ids.indexOf(id)) }] : []
    })
    if (!values.length) return []
    const nums = values.map((v) => v.value)
    return [{
      criterionId: c.criterionId,
      title: c.title,
      min: c.scale.min ?? 1,
      max: c.scale.max ?? (levels || 5),
      values,
      median: median(nums),
      spread: nums.length > 1 ? Math.max(...nums) - Math.min(...nums) : null,
    }]
  })
}
