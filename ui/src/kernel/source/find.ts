// Find in the paper: the reader's words looked up in the source's own passages,
// in reading order. Case, ligatures and runs of spaces are folded away, every
// word must be there, and the words as the passage sets them come back so the
// page can paint them.
import type { Span } from './adapters'

export interface Found {
  span: Span
  /** Where the words fall in the passage's text: the phrase, else its longest word. */
  start: number
  end: number
  /** The words as the passage sets them. */
  quote: string
}

export interface Part {
  text: string
  hit: boolean
}

interface Folded {
  text: string
  /** For each folded character, the index of the character it came from. */
  from: number[]
}

function fold(s: string): Folded {
  let text = ''
  const from: number[] = []
  for (let i = 0; i < s.length; i++) {
    const c = s[i]!
    if (/\s/.test(c)) {
      if (text && !text.endsWith(' ')) {
        text += ' '
        from.push(i)
      }
      continue
    }
    const f = c.normalize('NFKC').toLowerCase()
    for (let k = 0; k < f.length; k++) from.push(i)
    text += f
  }
  return { text, from }
}

/** The query's words, folded; the shortest query worth looking up is two letters. */
export function wordsOf(query: string): string[] {
  const text = fold(query).text.trim()
  return text.length < 2 ? [] : text.split(' ')
}

function range(f: Folded, at: number, len: number): [number, number] {
  return [f.from[at]!, f.from[at + len - 1]! + 1]
}

export function findIn(spans: readonly Span[], query: string): Found[] {
  const words = wordsOf(query)
  if (!words.length) return []
  const phrase = words.join(' ')
  const longest = words.reduce((a, b) => (b.length > a.length ? b : a))
  const out: Found[] = []
  for (const span of spans) {
    const f = fold(span.text)
    if (!words.every((w) => f.text.includes(w))) continue
    const at = f.text.indexOf(phrase)
    const [start, end] = at >= 0 ? range(f, at, phrase.length) : range(f, f.text.indexOf(longest), longest.length)
    out.push({ span, start, end, quote: span.text.slice(start, end) })
  }
  return out
}

/** Markdown's heading marks and a description's stored label are not the passage's words. */
const LEAD = /^(#+\s*|\[(Figure|Equation) description\]\s*)/

/** A figure or equation the reading machine described: its words are a machine's, not the page's. */
export function describedAs(span: Span): 'figure' | 'equation' | null {
  const kind = /^\[(Figure|Equation) description\]/.exec(span.text)?.[1]
  return kind ? (kind.toLowerCase() as 'figure' | 'equation') : null
}

/** The passage cut down around where the words fall, with every one of them marked. */
export function excerpt(found: Found, query: string, before = 48, room = 200): Part[] {
  const text = found.span.text
  const lead = LEAD.exec(text)?.[0].length ?? 0
  let a = Math.max(lead, found.start - before)
  let b = Math.min(text.length, a + room)
  if (a > lead) a = text.indexOf(' ', a) + 1 || a
  if (a > found.start) a = found.start
  if (b < text.length) b = Math.max(found.end, text.lastIndexOf(' ', b))
  const cut = text.slice(a, b)
  const f = fold(cut)
  const marks: [number, number][] = []
  for (const w of wordsOf(query)) {
    for (let i = f.text.indexOf(w); i >= 0; i = f.text.indexOf(w, i + w.length)) marks.push(range(f, i, w.length))
  }
  marks.sort((x, y) => x[0] - y[0])
  const parts: Part[] = []
  let at = 0
  for (const [s, e] of marks) {
    if (e <= at) continue
    if (s > at) parts.push({ text: cut.slice(at, s), hit: false })
    parts.push({ text: cut.slice(Math.max(s, at), e), hit: true })
    at = e
  }
  if (at < cut.length) parts.push({ text: cut.slice(at), hit: false })
  if (a > lead) parts.unshift({ text: '…', hit: false })
  if (b < text.length) parts.push({ text: '…', hit: false })
  return parts
}
