// Quote-check words and shapes (spec 08, sections 2 and 6). A quote check is
// not a fact check: it says whether the quoted words are in the stored span.
// Matches stay quiet; every other state shows its words. The source noun is
// "source" in the kernel; an app may provide its own ("the document").
import { inject, provide, toValue, type InjectionKey, type MaybeRefOrGetter } from 'vue'

export type VerifyKey = 'match' | 'partly' | 'missing' | 'numbers' | 'contradicted' | 'unchecked' | 'uncited'

export interface VerifyState {
  key: VerifyKey
  /** Visible words; the match state shows only its square. */
  word: string
  /** Tooltip and screen reader text. */
  detail: string
  quiet: boolean
}

export const MATCH_DETAIL = 'The quotation matches the stored span. The interpretation has not been checked.'

const nounKey: InjectionKey<MaybeRefOrGetter<string>> = Symbol('source-noun')

/** Lets an app name its source in quote checks below this component. */
export function provideSourceNoun(noun: MaybeRefOrGetter<string>): void {
  provide(nounKey, noun)
}

/** The provided noun, read inside a computed so it follows the route. */
export function useSourceNoun(): () => string {
  const noun = inject(nounKey, 'source')
  return () => toValue(noun)
}

/** Numbers a claim states that its quotes do not contain, from `ext.unsupported_numbers`. */
export function unsupportedNumbers(ext: Record<string, unknown> | null | undefined): string[] {
  const raw = ext?.unsupported_numbers
  return Array.isArray(raw) ? raw.filter((n): n is string => typeof n === 'string' && n.length > 0) : []
}

export function verifyState(
  status: string | null | undefined,
  numbers: readonly string[] = [],
  noun = 'source',
): VerifyState | null {
  if (numbers.length && status !== 'contradicted' && status !== 'unverified') {
    return {
      key: 'numbers',
      word: 'Number not in the quote',
      detail: `The claim states ${numbers.join(', ')}, which the quoted words do not contain.`,
      quiet: false,
    }
  }
  switch (status) {
    case 'verified':
      return { key: 'match', word: 'Quote matches', detail: MATCH_DETAIL, quiet: true }
    case 'partially_verified':
      return { key: 'partly', word: 'Partly matches', detail: `Part of the quotation matches the stored span; the rest is not in the ${noun}.`, quiet: false }
    case 'unverified':
      return { key: 'missing', word: `Quote not in the ${noun}`, detail: `The quoted words were not found in the ${noun}.`, quiet: false }
    case 'contradicted':
      return { key: 'contradicted', word: 'Contradicted', detail: `The ${noun} says something different from the claim.`, quiet: false }
    case 'not_checked':
      return { key: 'unchecked', word: 'Not checked', detail: 'This quotation has not been checked yet.', quiet: false }
    case 'uncited':
      return { key: 'uncited', word: 'No citation', detail: 'The claim cites nothing.', quiet: false }
    default:
      return null
  }
}

export interface CitationSummary {
  matched: number
  total: number
  /** Quotes that did not match; always listed, even when the list is collapsed. */
  unmatched: number
  text: string
}

/** "7 of 7 quotes match the source", or for one "The quote matches the source". Uncited and unchecked entries do not count as quotes. */
export function citationSummary(statuses: readonly (string | null | undefined)[], noun = 'source'): CitationSummary {
  const checked = statuses.filter((s) => s && s !== 'uncited' && s !== 'not_checked')
  const matched = checked.filter((s) => s === 'verified').length
  const total = checked.length
  const text =
    total === 0 ? 'No quotes checked'
    : total === 1 ? `The quote ${matched ? 'matches' : 'does not match'} the ${noun}`
    : `${matched} of ${total} quotes match the ${noun}`
  return { matched, total, unmatched: total - matched, text }
}
