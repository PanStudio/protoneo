// The splits the panel left for you to rule on. A split score has two camps,
// the seats at its lowest and its highest, with any seat between them named
// apart; siding with a camp takes its score. A disputed point holds or falls.
import { formatValue, type Criterion, type LedgerSnapshot } from '../../../kernel/run/adapters'
import { axisFor, positionOf } from '../../../kernel/run/stances'
import type { Answer, Side, Worksheet, WorksheetField } from './api'
import { questionTitle, scaleOptions } from './words'

export interface Camp {
  rank: number
  /** How the form or the scale says this score. */
  label: string
  /** The form option the camp stands on, when the split is on a rating field. */
  option: Answer | null
  seats: string[]
}

export interface Split {
  low: Camp
  high: Camp
  between: { seat: string; label: string }[]
}

interface Stand {
  rank: number
  label: string
  option: Answer | null
}

/** Seats grouped by where they stand; null unless they stand at two places at least. */
export function splitOf(stands: Record<string, Stand>): Split | null {
  const seats = Object.entries(stands).sort(([a, x], [b, y]) => x.rank - y.rank || a.localeCompare(b))
  if (seats.length < 2) return null
  const [lo, hi] = [seats[0]![1].rank, seats[seats.length - 1]![1].rank]
  if (lo === hi) return null
  const camp = (rank: number): Camp => {
    const at = seats.filter(([, s]) => s.rank === rank)
    return { rank, label: at[0]![1].label, option: at[0]![1].option, seats: at.map(([p]) => p) }
  }
  const between = seats.filter(([, s]) => s.rank !== lo && s.rank !== hi).map(([seat, s]) => ({ seat, label: s.label }))
  return { low: camp(lo), high: camp(hi), between }
}

/** A rating field's split, from each seat's stance as one of the form's options. */
export function fieldSplit(field: WorksheetField): Split | null {
  const scale = scaleOptions(field.options)
  const stands: Record<string, Stand> = {}
  for (const [seat, option] of Object.entries(field.seats)) {
    const rank = field.options.indexOf(String(option))
    const o = scale[rank]
    if (o) stands[seat] = { rank, label: o.label.length > 28 ? String(o.value) : `${o.value} · ${o.label}`, option }
  }
  return splitOf(stands)
}

/** A criterion's split straight from the panel's stances, for a score the form does not ask. */
export function criterionSplit(criterion: Criterion, snapshot: LedgerSnapshot | null): Split | null {
  const axis = axisFor(criterion.scale)
  const stands: Record<string, Stand> = {}
  for (const [seat, byCriterion] of Object.entries(snapshot?.stances ?? {})) {
    const value = byCriterion[criterion.criterionId]?.value
    const rank = positionOf(criterion.scale, value)
    if (rank === null) continue
    const tick = axis?.ticks.find((t) => t.y === rank)?.label
    const said = formatValue(value)
    const of = typeof value === 'number' && criterion.scale.max !== null ? `${said} of ${criterion.scale.max}` : said
    stands[seat] = { rank, label: tick && tick !== said ? `${said} · ${tick}` : of, option: null }
  }
  return splitOf(stands)
}

/** The score a side takes on a rating field, or null when the ruling leaves the score alone. */
export function sideValue(split: Split, side: Side): Answer | null {
  if (side === 'higher') return split.high.option
  if (side === 'lower') return split.low.option
  return null
}

/** The open cruxes the form has no rating for, and the claims in dispute. */
export function looseCruxes(sheet: Worksheet): { criteria: string[]; claims: string[] } {
  const rated = new Set(sheet.fields.map((f) => f.criterionId).filter(Boolean))
  const ids = [...new Set([...sheet.cruxes, ...Object.keys(sheet.rulings)])]
  return {
    criteria: ids.filter((c) => c.startsWith('criterion:') && !rated.has(c.slice(10))).map((c) => c.slice(10)),
    claims: ids.filter((c) => c.startsWith('claim:')).map((c) => c.slice(6)),
  }
}

const SIDE_WORDS: Record<Side, string> = { higher: 'with the higher score', lower: 'with the lower score', holds: 'that it holds', falls: 'that it falls', neither: 'for neither side' }

/** The live line after a ruling: what you ruled, and the score it took if any. */
export function rulingSaid(title: string, side: Side | null, score: string | null): string {
  const name = questionTitle(title)
  if (side === null) return `${name}: your ruling is withdrawn.`
  return `${name}: you ruled ${SIDE_WORDS[side]}.${score ? ` Your score is ${score}.` : ''}`
}

// The note the review policy appends when the rubric caps a score (policy._score_basis):
// "Lowered from 4 to 2: w1 is major and hard to fix."
const CAP = /\s*Lowered from '?([^':]+?)'? to '?([^':]+?)'?: \S+ is ([^.]+)\.?\s*$/

/** A seat's reason with the cap note taken off its end, said in people words up front. */
export function cappedReason(text: string): { reason: string; capped: string | null } {
  const m = CAP.exec(text)
  if (!m) return { reason: text, capped: null }
  return { reason: text.slice(0, m.index).trim(), capped: `Scored ${m[1]}, lowered to ${m[2]}: the weakness it rests on is ${m[3]}.` }
}
