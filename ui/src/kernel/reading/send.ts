// Sending one of the reader's notes into a run, and what the run's panel will
// read when it arrives. The note stays private; the run gets a copy as an event
// of its human chair. The citations are worked out here by the server's rules
// (sources/notes.py note_citations, sources/verify.py verify_quote) so the
// reader confirms what will be sent; the event the server returns is the record.
import type { components } from '../api/schema'
import type { Participant } from '../run/adapters'
import type { Span } from '../source/adapters'
import type { Note } from './types'

export type SentEvent = components['schemas']['LedgerEvent']
/** Unknown fields are refused. */
export type NoteSendBody = components['schemas']['NoteSend']
export type SendKind = NoteSendBody['kind']

export const SEND_KINDS: readonly { id: SendKind; label: string; hint: string }[] = [
  { id: 'question', label: 'Question', hint: 'Stays open until each participant it is addressed to answers it.' },
  { id: 'note', label: 'Note', hint: 'Context the panel reads on its next step. Nobody has to answer it.' },
]

/** The server's limits: a cited quote is cut to 600 characters, an opening to 160, a quote in the panel's view to 120. */
export const SEND_LIMITS = { quote: 600, opening: 160, shown: 120 } as const
const MIN_WINDOW_TOKENS = 4

/** The run's chair, who speaks the note. The server takes the first human chair or moderator and refuses without one. */
export function chairOf(participants: readonly Participant[]): Participant | null {
  return participants.find((p) => p.kind === 'human' && (p.role.toLowerCase() === 'chair' || p.capabilities.includes('moderate'))) ?? null
}

/** Who a question can be put to: the run's models, without the clerk who only transcribes. */
export function addressable(participants: readonly Participant[]): Participant[] {
  return participants.filter((p) => p.kind !== 'human' && !p.capabilities.includes('clerk'))
}

/** Spacing collapsed, then cut at a word boundary to `limit` characters (counted as the server counts them). */
export function clipWords(text: string, limit: number): string {
  const chars = Array.from(text.split(/\s+/).filter(Boolean).join(' '))
  if (chars.length <= limit) return chars.join('')
  const cut = chars.lastIndexOf(' ', limit)
  return chars.slice(0, cut > 0 ? cut : limit).join('')
}

const INVISIBLE = /\u00AD|\u200B|\u200C|\u200D|\u2060|\uFEFF/g
const SINGLE = /[\u2018\u2019\u201A\u201B\u2032\u00B4]/g
const DOUBLE = /[\u201C\u201D\u201E\u201F\u2033\u00AB\u00BB]/g
const DASH = /[\u2010\u2011\u2012\u2013\u2014\u2015\u2212\uFE58\uFE63\uFF0D]/g
const EMPHASIS = /\*+|_+|`+|\\(?=[^\p{L}\p{N}_\s])/gu
const JOIN = /(?<=\p{L})-\s*(?=[\p{L}\p{N}])|(?<=[\p{L}\p{N}])-\s*(?=\p{L})/gu
const TOKEN = /[\p{L}\p{N}]+(?:[.,][\p{L}\p{N}]+)*/gu
const ELLIPSIS = /\s*[[(]?\s*\.{3,}\s*[\])]?\s*/
const ALNUM = /[\p{L}\p{N}]/u

/** The comparison form of text, as the server's quote check builds it. */
export function normalize(text: string): string {
  return text
    .normalize('NFKC')
    .replace(INVISIBLE, '')
    .replace(SINGLE, "'")
    .replace(DOUBLE, '"')
    .replace(DASH, '-')
    .replace(EMPHASIS, '')
    .replace(JOIN, '')
    .toLowerCase()
    .replace(/ß/g, 'ss')
    .replace(/ς/g, 'σ')
    .replace(/\s+/g, ' ')
    .trim()
}

function strip(text: string, chars: string): string {
  let a = 0
  let b = text.length
  while (a < b && chars.includes(text[a]!)) a++
  while (b > a && chars.includes(text[b - 1]!)) b--
  return text.slice(a, b)
}

function fragments(quote: string): string[] {
  return strip(normalize(quote), ' ,.;:!?"\'()')
    .split(ELLIPSIS)
    .map((part) => strip(part, ' "\''))
    .filter(Boolean)
}

function exact(fragment: string, text: string): boolean {
  const escaped = fragment.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const head = ALNUM.test(fragment[0] ?? '') ? '(?<![\\p{L}\\p{N}])(?<![\\p{L}\\p{N}][.,])' : ''
  const tail = ALNUM.test(fragment.at(-1) ?? '') ? '(?![\\p{L}\\p{N}]|[.,][\\p{L}\\p{N}])' : ''
  return new RegExp(head + escaped + tail, 'u').test(text)
}

/** true and false are certain; null means the words are not there verbatim, but the server's looser word alignment might still find them. */
export type Holds = boolean | null

export function holdsQuote(quote: string, text: string, prev: string | null = null, next: string | null = null): Holds {
  const parts = fragments(quote)
  if (!parts.length) return false
  const candidates = [text, ...(next === null ? [] : [`${text}\n${next}`]), ...(prev === null ? [] : [`${prev}\n${text}`])]
  let unsure = false
  for (const candidate of candidates) {
    const norm = normalize(candidate)
    const found = parts.map((f): Holds => {
      const count = f.match(TOKEN)?.length ?? 0
      return count > 0 && exact(f, norm) ? true : count >= MIN_WINDOW_TOKENS ? null : false
    })
    if (found.every((f) => f === true)) return true
    if (!found.includes(false)) unsure = true
  }
  return unsure ? null : false
}

export interface OutgoingCitation {
  spanId: string
  /** The words the citation carries: the reader's quote, or the span's opening words. */
  quote: string
  by: 'quote' | 'opening'
}

export interface Outgoing {
  citations: OutgoingCitation[]
  /** False when the server's looser word alignment could cite the quote where this check did not. */
  sure: boolean
}

/** The note's anchor as the citations the run will receive. Spans are the source's, in reading order. */
export function outgoingCitations(note: Note, spans: readonly Span[]): Outgoing {
  const at = new Map(spans.map((s, i) => [s.spanId, i]))
  const quote = note.anchor.quote_status === 'verified' ? clipWords(note.anchor.quote ?? '', SEND_LIMITS.quote) : ''
  let sure = true
  const holds = (i: number, alone = false): boolean => {
    if (!quote) return false
    const near = (j: number) => (alone ? null : (spans[j]?.text ?? null))
    const h = holdsQuote(quote, spans[i]!.text, near(i - 1), near(i + 1))
    if (h === null) sure = false
    return h === true
  }
  let anchored = note.anchor.span_ids.flatMap((id) => (at.has(id) ? [at.get(id)!] : []))
  if (!anchored.length && quote) {
    // A whole-source note: the first span holding the quote alone, else with a neighbour.
    let hit = spans.findIndex((_, i) => holds(i, true))
    if (hit < 0) hit = spans.findIndex((_, i) => holds(i))
    anchored = hit < 0 ? [] : [hit]
  }
  const citations = anchored.map((i): OutgoingCitation => {
    const span = spans[i]!
    return holds(i) ? { spanId: span.spanId, quote, by: 'quote' } : { spanId: span.spanId, quote: clipWords(span.text, SEND_LIMITS.opening), by: 'opening' }
  })
  return { citations, sure }
}

/** A quote as the panel's view of the record shows it: one line, cut at 120 characters. */
export function shownQuote(quote: string): string {
  const line = quote.split(/\s+/).filter(Boolean).join(' ')
  return line.length > SEND_LIMITS.shown ? `${line.slice(0, SEND_LIMITS.shown - 1)}…` : line
}

/** The note's body as the panel reads it: the record shows an event's text on one line. */
export function shownText(body: string): string {
  return body.split(/\s+/).filter(Boolean).join(' ')
}
