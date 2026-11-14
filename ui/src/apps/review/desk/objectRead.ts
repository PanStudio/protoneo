// The figure and table reader: what an object shows, what the text says of it,
// and whether the numbers the text gives with it are the ones it holds. A
// table's cells are the paper's own words, so a number cited with a table and
// found in no cell is flagged; one that is the difference or ratio of two cells
// in a line is said to be worked out. A count of the setup ("8 GPUs") is only
// marked when a cell holds it. A figure's values are read by eye and
// its description is a machine's, so a figure is checked against nothing and
// flags nothing: a number the description also reads is only marked as such.
import type { ObjectEntry, Span } from '../../../kernel/source/adapters'
import { descriptionText, pipeTable } from '../../../kernel/source/navigator'
import { unspaced, value } from './claimsMap'

export interface Cell {
  row: number
  col: number
  /** The row's name and the column's, as the table heads them. */
  where: string
}

export interface ReadTable {
  head: string[]
  rows: string[][]
  /** Enough numbers in it to check the text against. */
  numeric: boolean
}

/** in: a table's cell holds it. worked: two cells in a line give it. absent: no cell does.
 *  described: the figure's description reads it too. unread: it does not. */
export type Check = 'in' | 'worked' | 'absent' | 'described' | 'unread'

export interface Num {
  text: string
  value: string
  check: Check
  cells: Cell[]
  /** How it is worked out, as "28.4 − 26.36". */
  from: string | null
  /** Its number among the ones the table holds, shown on the cell too. */
  mark: number | null
}

export type Piece = string | Num

export interface Mention {
  spanId: string
  page: number | null
  pieces: Piece[]
}

export interface ObjectRead {
  table: ReadTable | null
  description: string
  mentions: Mention[]
  /** The table's cells the text quotes, each once, by mark. */
  quoted: Num[]
  worked: Num[]
  absent: Num[]
  /** Numbers read off a figure, and how many its description shows. */
  read: number
  described: number
  summary: string
}

const NUMBER = /\d[\d,]*(?:\.\d+)?(?:e\d+)?/g
// Numbers that name rather than measure: a figure, table, section or citation.
const NAMING = /(?:\bfig(?:ure)?s?\.?|\btab(?:le)?s?\.?|\bsec(?:tion)?s?\.?|§|\beq(?:uation)?s?\.?|\brows?|\bcolumns?|\bstep|\[[^\]]*)\s*\(?$/i
const ORDINAL = /^(?:st|nd|rd|th)\b/i
// A count of what was run or used, as "100-256 runs" or "8 GPUs": the setup, not a value read off the object.
const COUNT =
  /^(?:\s?[-–]\s?\d[\d,.]*)?\s?(?:runs?|campaigns?|trials?|seeds?|repetitions?|iterations?|epochs?|steps?|nodes?|GPUs?|CPUs?|cores?|machines?|workers?|users?|participants?|samples?|examples?|images?|documents?|papers?|tasks?|queries|prompts?|sessions?|jobs?)\b/i
// A parse that ran a table's lines together leaves names too long to say.
const clip = (name: string) => (name.length > 48 ? `${name.slice(0, 46).trimEnd()}…` : name)
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
// "2.3 · 10 19" is one value, 2.3e19: its mantissa alone is another number.
const POWER = /\s*·\s*10\s*(\d+)/g
const powers = (text: string) => text.replace(POWER, 'e$1')
/** Text cut at each power of ten as the PDF spells it: odd parts are exponents, to print raised. */
export const powerParts = (text: string) => text.split(POWER)

interface Token {
  text: string
  value: string
  start: number
  /** Distinctive enough to check: a decimal, a percentage or ratio, or ten and above. */
  telling: boolean
  /** Said as a ratio: "3.2×", "3 times". */
  times: boolean
  /** Counts what was run or used; checked when a cell holds it, never flagged. */
  count: boolean
}

function tokens(text: string): Token[] {
  const out: Token[] = []
  for (const m of text.matchAll(NUMBER)) {
    const start = m.index!
    const before = text.slice(0, start)
    const after = text.slice(start + m[0].length)
    if (/[A-Za-z_.,]$/.test(before) || NAMING.test(before) || ORDINAL.test(after)) continue
    const [mantissa, power] = m[0].split('e')
    const v = value(mantissa!) + (power ? `e${power}` : '')
    if (/^(?:19|20)\d\d$/.test(v)) continue
    const times = /^\s?(?:×|x\b|times\b)/.test(after)
    const telling = m[0].includes('.') || Number(v) >= 10 || times || /^\s?%/.test(after)
    out.push({ text: m[0], value: v, start, telling, times, count: COUNT.test(after) })
  }
  return out
}

/** A cell as it prints: "( BLOCKED )" and "n =38 )", spaced so by the PDF's text, close up again. */
const closed = (cell: string) => cell.replace(/([([]) +/g, '$1').replace(/ +([)\]])/g, '$1').replace(/(\w) ?= ?(?=\w)/g, '$1 = ')

/** A pipe table read into a head (one name per column) and rows of cells. */
export function readTable(text: string): ReadTable | null {
  const cells = pipeTable(unspaced(text))?.map((r) => r.map(closed))
  if (!cells || cells.length < 2) return null
  const width = Math.max(...cells.map((r) => r.length))
  const pad = (r: string[]) => [...r, ...Array<string>(width - r.length).fill('')]
  // A line of data, not of names: most of its filled cells after the first start on a number.
  const data = (r: string[]) => {
    const filled = r.slice(1).filter(Boolean)
    return filled.length > 0 && filled.filter((c) => /^[∼~≈<>≤≥±]?\s*\d/.test(c)).length * 2 >= filled.length
  }
  // A table that starts on data, as a two-column list of measures does, has no head.
  const heads = data(cells[0]!) ? [pad([])] : [pad(cells[0]!)]
  let at = heads[0]!.some(Boolean) ? 1 : 0
  // A second head line names its columns under the first: no row name and no numbers.
  while (at && cells[at] && !cells[at]![0] && !data(cells[at]!)) heads.push(pad(cells[at++]!))
  const head = heads[0]!.map((_, c) => [...new Set(heads.map((h) => h[c]!).filter(Boolean))].join(' '))
  const rows = cells.slice(at).map(pad)
  const numeric = rows.flatMap((r) => tokens(powers(r.slice(1).join(' '))).filter((t) => t.telling)).length >= 3
  return { head, rows, numeric }
}

function cellIndex(table: ReadTable): Map<string, Cell[]> {
  const at = new Map<string, Cell[]>()
  let name = ''
  table.rows.forEach((r, row) => {
    name = r[0] || name
    r.forEach((text, col) => {
      if (col === 0 && table.head.length > 1) return
      for (const t of tokens(powers(text))) {
        const where = [clip(name), clip(table.head[col] ?? '')].filter(Boolean).join(' · ')
        at.set(t.value, [...(at.get(t.value) ?? []), { row, col, where }])
      }
    })
  })
  return at
}

/** The sentences of a passage that point to the object. */
function citing(text: string, object: ObjectEntry): string[] {
  const n = object.number?.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const kind = object.kind === 'table' ? 'tab(?:le)?s?\\.?' : 'fig(?:ure)?s?\\.?'
  const exact = n ? new RegExp(`\\b${kind}\\s*${n}\\b`, 'i') : null
  const loose = new RegExp(`\\b${kind}`, 'i')
  const sentences = unspaced(text.replace(/^#+\s+/, '')).split(/(?<=[.!?])\s+(?=[A-Z(["“])/)
  const hit = exact ? sentences.filter((s) => exact.test(s)) : []
  return hit.length ? hit : sentences.filter((s) => loose.test(s)).slice(0, 1)
}

/** The closest difference, or for a ratio the closest quotient, of a quoted cell and another in its row or column. */
function workedOut(n: Token, found: Num[], table: ReadTable): string | null {
  // Rounded as the text gives it: "2.0" is a tenth, so 2.04 is it and 2.1 is not.
  const places = n.text.split('.')[1]?.length ?? 0
  const target = Number(n.value)
  let best: [number, string] | null = null
  const consider = (x: number, how: string) => {
    const off = Math.abs(x - target)
    if (Number(x.toFixed(places)) === target && (!best || off < best[0])) best = [off, how]
  }
  for (const a of found)
    for (const cell of a.cells) {
      const line = [...table.rows[cell.row]!.slice(1), ...table.rows.map((r) => r[cell.col]!)]
      for (const b of line.flatMap((text) => tokens(powers(text)))) {
        const [x, y] = [Number(a.value), Number(b.value)]
        const [hi, lo] = x > y ? [a.value, b.value] : [b.value, a.value]
        if (b.value === a.value || !y) continue
        if (n.times) consider(Math.max(x, y) / Math.min(x, y), `${hi} ÷ ${lo}`)
        else consider(Math.abs(x - y), `${hi} − ${lo}`)
      }
    }
  return best?.[1] ?? null
}

export function readObject(object: ObjectEntry, spans: ReadonlyMap<string, Span>): ObjectRead {
  const span = object.span_id ? (spans.get(object.span_id) ?? null) : null
  const table = object.kind === 'table' && span ? readTable(span.text) : null
  const description = object.kind === 'table' ? '' : descriptionText(span)
  const cells = table?.numeric ? cellIndex(table) : null
  const seen = new Set(
    tokens(powers(unspaced(description)))
      .filter((t) => t.telling)
      .map((t) => t.value),
  )
  const own = new Set([object.span_id, ...object.caption_span_ids])
  const quoted = new Map<string, Num>()
  const worked: Num[] = []
  const absent: Num[] = []
  let read = 0
  let described = 0

  const mentions: Mention[] = []
  for (const spanId of new Set(object.mentions)) {
    const s = spans.get(spanId)
    if (!s || own.has(spanId)) continue
    for (const sentence of citing(s.text, object)) {
      const found: Num[] = []
      const nums = tokens(powers(sentence)).filter((t) => t.telling)
      const checked = new Map<Token, Num>()
      for (const t of nums) {
        const at = cells?.get(t.value)
        if (cells && at) {
          const num = quoted.get(t.value) ?? { text: t.text, value: t.value, check: 'in' as const, cells: at, from: null, mark: quoted.size + 1 }
          quoted.set(t.value, num)
          found.push(num)
          checked.set(t, num)
        }
      }
      for (const t of nums) {
        if (checked.has(t) || t.count) continue
        if (cells) {
          const from = workedOut(t, found, table!)
          const num: Num = { text: t.text, value: t.value, check: from ? 'worked' : 'absent', cells: [], from, mark: null }
          ;(from ? worked : absent).push(num)
          checked.set(t, num)
        } else if (object.kind === 'figure') {
          const check = seen.has(t.value) ? 'described' : 'unread'
          read += 1
          if (check === 'described') described += 1
          checked.set(t, { text: t.text, value: t.value, check, cells: [], from: null, mark: null })
        }
      }
      mentions.push({ spanId, page: s.locator.page ?? null, pieces: pieces(powers(sentence), sentence, checked) })
    }
  }
  const result = { table, description, mentions, quoted: [...quoted.values()], worked, absent, read, described }
  return { ...result, summary: summary(object, result) }
}

/** The sentence as written, cut around each checked number. */
function pieces(scanned: string, sentence: string, checked: Map<Token, Num>): Piece[] {
  // Offsets come from the scanned text; it differs from the sentence only after a power of ten.
  if (scanned !== sentence) return [sentence]
  const out: Piece[] = []
  let at = 0
  for (const [t, num] of [...checked].sort(([a], [b]) => a.start - b.start)) {
    if (t.start > at) out.push(sentence.slice(at, t.start))
    out.push(num)
    at = t.start + t.text.length
  }
  if (at < sentence.length) out.push(sentence.slice(at))
  return out
}

function summary(object: ObjectEntry, r: Omit<ObjectRead, 'summary'>): string {
  const times = r.mentions.length
  if (!times) return 'No passage of the text points to it.'
  const pointed = `The text points to it ${times === 1 ? 'once' : `${times} times`}`
  if (object.kind === 'table') {
    if (!r.table?.numeric) return `${pointed}. It holds words more than numbers, so there is nothing to check.`
    const [q, w, a] = [r.quoted.length, r.worked.length, r.absent.length]
    if (!q && !w && !a) return `${pointed}, without quoting a number from it.`
    const out = [q ? `The text quotes ${plural(q, 'number')} from it${w || a ? '' : ', each one in the table'}.` : 'The text quotes no number the table holds.']
    if (w) out.push(`${plural(w, 'number')} ${w === 1 ? 'is' : 'are'} worked out from its cells.`)
    if (a) out.push(`${plural(a, 'number')} cited with it ${a === 1 ? 'is' : 'are'} in no cell.`)
    return out.join(' ')
  }
  if (!r.read) return `${pointed}, without reading a number off it.`
  const one = r.read === 1
  const shows = !r.description
    ? ''
    : r.described === r.read
      ? `; its description shows ${one ? 'it' : 'all of them'}`
      : r.described
        ? `; its description shows ${r.described} of them`
        : one
          ? '; its description does not show it'
          : '; its description shows none of them'
  return `The text reads ${plural(r.read, 'number')} off it${shows}.`
}
