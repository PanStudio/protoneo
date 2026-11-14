// What a word under the pointer stands for, from the paper's own lists: a
// citation marker resolves to its reference entries, a term or acronym to the
// paper's definition of it. Nothing is guessed beyond the lists; a marker that
// names no entry says so, and so does one whose entry is not by the author the
// sentence names before it.
import type { ReferenceEntry } from '../source/adapters'
import type { DefinitionAid } from './types'

export interface Found {
  start: number
  end: number
}

export interface MarkerFound extends Found {
  numbers: number[]
}

export interface TermFound extends Found {
  aid: DefinitionAid
}

/** At most this many numbers from one range, so "[1–9999]" stays a list. */
const RANGE = 40
const GROUP = /\[(\d{1,4}(?:\s*[,;–-]\s*\d{1,4})*)\]/g

/** The numbers a marker's inside names: "3, 5–7" is 3, 5, 6 and 7. */
export function markerNumbers(inside: string): number[] {
  const out: number[] = []
  for (const part of inside.split(/\s*[,;]\s*/)) {
    const [a, b] = part.split(/\s*[–-]\s*/).map(Number)
    if (a === undefined || Number.isNaN(a)) continue
    if (b === undefined || Number.isNaN(b) || b < a || b - a > RANGE) out.push(a)
    else for (let n = a; n <= b; n++) out.push(n)
  }
  return [...new Set(out)]
}

/** The bracketed citation marker that covers `offset` in `text`, if one does. */
export function markerAt(text: string, offset: number): MarkerFound | null {
  for (const m of text.matchAll(GROUP)) {
    const start = m.index
    const end = start + m[0].length
    if (offset >= start && offset < end) return { start, end, numbers: markerNumbers(m[1]!) }
  }
  return null
}

const WORD = /[\p{L}\p{N}]/u
const allCaps = (term: string) => term === term.toUpperCase() && /\p{Lu}/u.test(term)
const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** One entry per term, the first the paper gives; a list repeats an acronym for each place it is defined. */
export function termsOf(aids: readonly DefinitionAid[]): DefinitionAid[] {
  const seen = new Map<string, DefinitionAid>()
  for (const a of aids) if (a.term.trim() && !seen.has(a.term)) seen.set(a.term, a)
  return [...seen.values()]
}

/**
 * The defined term that covers `offset`, longest first. An acronym matches as
 * written and in the plural ("LLMs"); a word term matches in any case. Edges
 * must not run into a word, so "MR" is not found in "MRI".
 */
export function termAt(text: string, offset: number, terms: readonly DefinitionAid[]): TermFound | null {
  let best: TermFound | null = null
  for (const aid of terms) {
    for (const m of text.matchAll(termPattern(aid.term))) {
      const start = m.index
      const end = start + m[0].length
      if (offset < start || offset >= end) continue
      if (!best || end - start > best.end - best.start) best = { start, end, aid }
    }
  }
  return best
}

function termPattern(raw: string): RegExp {
  const term = raw.trim()
  const caps = allCaps(term)
  const left = WORD.test(term[0]!) ? '(?<![\\p{L}\\p{N}])' : ''
  const right = WORD.test(term.at(-1)!) ? '(?![\\p{L}\\p{N}])' : ''
  return new RegExp(`${left}${escape(term)}${caps ? 's?' : ''}${right}`, caps ? 'gu' : 'giu')
}

/** Every marker and defined term in `text`, by where each starts; overlaps are kept for the caller to weigh. */
export function aidsIn(text: string, terms: readonly DefinitionAid[]): (MarkerFound | TermFound)[] {
  const out: (MarkerFound | TermFound)[] = []
  for (const m of text.matchAll(GROUP)) out.push({ start: m.index, end: m.index + m[0].length, numbers: markerNumbers(m[1]!) })
  for (const aid of terms) for (const m of text.matchAll(termPattern(aid.term))) out.push({ start: m.index, end: m.index + m[0].length, aid })
  return out.sort((a, b) => a.start - b.start)
}

export interface PeekBox { left: number; top: number; bottom: number; width: number; height: number }
export interface Cited { n: number; entry: ReferenceEntry | null; line: ReferenceLine | null; page: number | null }
/** An aid on show: where its word sits on screen and what the paper's lists say of it. */
export type Peek = { key: string; at: PeekBox } & ({ kind: 'marker'; label: string; cited: Cited[]; misnamed?: Misnamed | null } | { kind: 'term'; aid: DefinitionAid })

export interface ReferenceLine {
  /** "Ba et al.", "Li and Hoefler"; empty when the authors cannot be told apart. */
  who: string
  title: string
  year: number | null
}

const NOT_AN_END = /(?:^|\s)(?:\p{Lu}|vol|no|pp|Proc|Conf|Int|Jr|Inc|eds?|St|Dept|Univ)$/u
const INITIALS = /^(?:\p{Lu}\.\s*-?\s*)*\p{Lu}\.?$/u
const BODY = /\b(?:of|for|the|and)\b|Department|Universit|Laborator|Center|Centre|Facility|Institute|Foundation|House|Agency|Office|Council|Association|Society|Consortium/
const DITTO = /^[-‐‒–—―_]{2,}$|^—$/
const ACCENT: Record<string, string> = { '´': '\u0301', '`': '\u0300', '¨': '\u0308', 'ˆ': '\u0302', '˜': '\u0303', 'ˇ': '\u030C', '¸': '\u0327' }

/** A PDF sets an accent apart from its letter ("Ayg¨ un"); put them back together ("Aygün"). */
export function rejoinAccents(text: string): string {
  return text
    .replace(/\s?([´`¨ˆ˜ˇ¸])\s?(\p{L})/gu, (_, mark: string, letter: string) => (letter === 'ı' ? 'i' : letter) + ACCENT[mark])
    .normalize('NFC')
}

/** The sentence ends of a reference, skipping the full stops of initials and abbreviations. */
function sentences(text: string): string[] {
  const out: string[] = []
  let from = 0
  for (const m of text.matchAll(/([.?!])\s+(?=[\p{Lu}\p{N}'"‘“]|arXiv|https?:|doi:)/gu)) {
    if (m[1] === '.' && NOT_AN_END.test(text.slice(from, m.index))) continue
    out.push(text.slice(from, m.index + (m[1] === '.' ? 0 : 1)).trim())
    from = m.index + m[0].length
  }
  out.push(text.slice(from).trim())
  return out.filter(Boolean)
}

function surname(author: string): string {
  const words = author.replace(/\.(?=\S)/g, '. ').split(/\s+/).filter((w) => w && !INITIALS.test(w))
  return words.at(-1) ?? ''
}

/** A person by surname; a body such as "The White House" by its whole name. */
function named(author: string): string {
  if (!/\p{L}/u.test(author)) return ''
  if (BODY.test(author)) return author.length > 40 ? `${author.slice(0, 39)}…` : author
  return surname(author)
}

/** A reference entry in one line: who, what and when, read from its text; `same` is who a "——" for the authors stands for. */
export function referenceLine(ref: Pick<ReferenceEntry, 'text' | 'year'>, same = ''): ReferenceLine {
  const text = rejoinAccents(ref.text.replace(/\s+/g, ' ').replace(/\s+([,.;:])/g, '$1').trim())
  const year = ref.year ?? Number(text.match(/\b(?:19|20)\d{2}\b(?!.*\b(?:19|20)\d{2}\b)/)?.[0] ?? NaN)
  const quoted = text.match(/[‘“'"](.{2,}?[,.?!])[’”'"]/) ?? text.match(/[‘“]([^’”]{8,})[’”]/)
  const parts = sentences(text)
  const authors = quoted ? text.slice(0, quoted.index).replace(/[,\s]+$/, '') : (parts.length > 1 ? parts[0]! : '')
  const title = (quoted?.[1] ?? (parts.length > 1 ? parts[1]! : text)).replace(/[,.\s]+$/, '').replace(/,\s*(?:19|20)\d{2}$/, '')
  if (DITTO.test(authors)) return { who: same, title, year: Number.isFinite(year) ? year : null }
  const names = authors.split(/\s*,\s*|\s+and\s+|\s*&\s*/).map((a) => a.trim()).filter((a) => a && !INITIALS.test(a) && a !== 'and')
  const many = /\bet al\b/.test(authors) || names.length > 2
  const first = named(names[0]?.replace(/\bet al\b\.?/, '').trim() ?? '')
  const who = !first ? '' : many ? `${first} et al.` : names.length === 2 ? `${first} and ${named(names[1]!)}` : first
  return { who, title, year: Number.isFinite(year) ? year : null }
}

/** Every entry's line in list order, so an entry that repeats the authors before it ("——") names them. */
export function referenceLines<T extends Pick<ReferenceEntry, 'text' | 'year'>>(refs: readonly T[]): Map<T, ReferenceLine> {
  const out = new Map<T, ReferenceLine>()
  let who = ''
  for (const r of refs) {
    const line = referenceLine(r, who)
    who = line.who
    out.set(r, line)
  }
  return out
}

// "Wang et al. [47]", "Li and Hoefler [3]": the author a sentence names before a marker.
const NAMED_BEFORE = /([\p{Lu}][\p{L}'’-]+)(?:\s+et\s+al\.?|\s+(?:and|&)\s+[\p{Lu}][\p{L}'’-]+)\s*,?\s*$/u
const fold = (text: string) => rejoinAccents(text).normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()

/** The author named just before a marker, read from the text that precedes it, or null. */
export function namedBefore(before: string): string | null {
  return NAMED_BEFORE.exec(before.slice(-80))?.[1] ?? null
}

/** A marker whose entries do not carry the author the text names, and the entries that author leads. */
export interface Misnamed<T = ReferenceEntry> {
  name: string
  leads: T[]
}

/**
 * Whether the entries a marker cites are by the author the text names before it.
 * It speaks only when it is sure: every cited entry is in the list, none of them
 * carries the name anywhere, and the name leads some other entry, so it is an
 * author and not a system called "Kyber and BFQ".
 */
export function misnamed<T extends Pick<ReferenceEntry, 'text' | 'number'>>(
  name: string | null,
  cited: readonly (T | null)[],
  lines: ReadonlyMap<T, ReferenceLine>,
): Misnamed<T> | null {
  if (!name || !cited.length || cited.some((e) => !e)) return null
  const want = fold(name)
  if (cited.some((e) => fold(e!.text).includes(want))) return null
  const leads: T[] = []
  for (const [entry, line] of lines) {
    if (entry.number != null && fold(line.who.split(/\s+(?:et al\.|and)\s*/)[0] ?? '') === want) leads.push(entry)
  }
  return leads.length ? { name, leads } : null
}
