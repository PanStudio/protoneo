// What a stored answer stands on and what it cost, in the words the exchange
// card shows. Every figure comes from the exchange; what it does not carry is
// said as not recorded, never guessed.
import { whereOfRole } from '../settings/adapters'
import { gatewayAddress, gatewayTrouble } from '../settings/gateway'
import type { Where } from '../ui/PProvenance.vue'
import { formatDuration, formatTokens, formatWhen } from '../ui/status'
import type { Anchor, Citation, Passage, ReaderAnswer, ReaderExchange } from './types'

export type SpanInfo = (spanId: string) => { page: number | null; label: string } | null

/** A citation to a span that does not exist cannot have matching words. */
export const citeStatus = (c: Citation): string => (c.status === 'missing_span' ? 'unverified' : c.status)

export interface NumberedCite {
  n: number
  citation: Citation
  view: { quote: string; status: string; page: number | null; span: string | null }
}

/** Every citation of the answer, numbered in reading order, with what its card shows. */
export function numberCites(answer: ReaderAnswer | null, spanInfo: SpanInfo): NumberedCite[][] {
  let n = 0
  return (answer?.paragraphs ?? []).map((p) =>
    p.citations.map((citation) => {
      const info = citation.span_id ? spanInfo(citation.span_id) : null
      n += 1
      return {
        n,
        citation,
        view: { quote: citation.quote, status: citeStatus(citation), page: info?.page ?? null, span: citation.event_id ? 'record' : (info?.label ?? null) },
      }
    }),
  )
}

/** Tokens and time spent, or the plain fact that neither was kept. */
export function answerCost(x: ReaderExchange | null | undefined): string {
  if (!x) return 'cost not recorded'
  const tokens = (x.prompt_tokens ?? 0) + (x.completion_tokens ?? 0)
  const ms = x.latency_ms ?? 0
  const parts = [tokens ? `${formatTokens(tokens)} tokens` : null, ms ? (ms < 1000 ? 'under 1 s' : formatDuration(ms / 1000)) : null]
  const said = parts.filter((p): p is string => !!p).join(' · ')
  return said || 'cost not recorded'
}

export const answerWhen = (x: ReaderExchange | null | undefined): string | null => (x ? formatWhen(x.completed_at ?? x.created_at) || null : null)

export interface AnswerFailure {
  /** What stopped the answer, in one sentence. */
  says: string
  /** The one thing to do before asking again, when it is known. */
  next: string | null
  /** The server's own words, when they say more than `says`. */
  detail: string | null
}

/** Why an answer failed, in plain words: a gateway that refused or did not answer is named with what to do. */
export function answerFailure(error: string | null | undefined, lead = 'The reader could not answer'): AnswerFailure {
  const detail = error?.trim() || null
  const at = gatewayAddress(detail)
  if (at && gatewayTrouble(detail) === 'refused')
    return { says: `${lead}: the gateway at ${at.label} refused the server's key.`, next: 'Restart the server with the key the gateway expects.', detail }
  if (at) return { says: `${lead}: the gateway at ${at.label} does not answer.`, next: 'Start the gateway, or check its address.', detail }
  if (detail && detail.length <= 120 && !/https?:\/\//.test(detail)) return { says: `${lead}: ${detail.replace(/^the reader\b/i, 'it').replace(/\.$/, '')}.`, next: null, detail: null }
  return { says: `${lead}.`, next: null, detail }
}

/** Where the model ran (this machine, the local network, the cloud), from the lineup the reader seat uses; null when the lineup does not say. */
export function localityOf(model: string | null | undefined, roles: readonly { role: string; modelKey: string; route: string; locality: string; node?: string }[]): Where | null {
  if (!model) return null
  const role = roles.find((r) => r.route === model || r.modelKey === model)
  if (!role) return null
  const where = whereOfRole({ node: role.node ?? '', locality: role.locality })
  return where === 'machine' ? 'local' : where
}

/** The passage a note on this answer hangs on: what was asked about, else its first cited span. */
export function answerPassage(anchor: Anchor, answer: ReaderAnswer | null, spanInfo: SpanInfo): Passage {
  const first = answer?.paragraphs.flatMap((p) => p.citations).find((c) => !!c.span_id)
  const spanIds = anchor.span_ids.length ? [...anchor.span_ids] : first?.span_id ? [first.span_id] : []
  return { spanIds, quote: anchor.span_ids.length ? (anchor.quote ?? null) : (first?.quote ?? null), page: spanIds[0] ? (spanInfo(spanIds[0])?.page ?? null) : null }
}

/** The question and answer as plain text, each quote with its page, for the clipboard. */
export function answerText(question: string, answer: ReaderAnswer, cites: readonly NumberedCite[][]): string {
  const paras = answer.paragraphs.map((p, i) => {
    const refs = (cites[i] ?? []).map((c) => `[${c.n}]`).join('')
    return refs ? `${p.text} ${refs}` : p.text
  })
  const quotes = cites.flat().map((c) => `[${c.n}] “${c.view.quote}”${c.view.page === null ? '' : ` (p. ${c.view.page})`}`)
  return [`Q: ${question}`, '', ...paras, ...(answer.unstated && answer.coverage !== 'answered' ? [answer.unstated] : []), ...(quotes.length ? ['', ...quotes] : [])].join('\n')
}
