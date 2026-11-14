// The figure and table reader: what an object shows, what the text says of it,
// and whether the numbers the text gives with it are the ones it holds. A
// table's cells are the paper's own words, so a number cited with a table and
// found in no cell is flagged; one that is the difference or ratio of two cells
// in a line, the sum of a row's cells under one head, or a percentage of them,
// is said to be worked out. A cell held to more places is the number as the
// text rounds it. A bound ("below 29 ms"), a round figure ("about 24 ms"), a
// percentage (more often a share of two values than a cell) and a number in a
// sentence that also points to another object are checked but never flagged. A count of the setup ("8 GPUs") is only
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

// "1,024" groups thousands; the comma in "62, missing" ends the number.
const NUMBER = /\d{1,3}(?:,\d{3})+(?:\.\d+)?(?:e\d+)?|\d+(?:\.\d+)?(?:e\d+)?/g
// Numbers that name rather than measure: a figure, table, section or citation.
const NAMING = /(?:\bfig(?:ure)?s?\.?|\btab(?:le)?s?\.?|\bsec(?:tion)?s?\.?|§|\beq(?:uation)?s?\.?|\brows?|\bcolumns?|\bstep|\[[^\]]*)\s*\(?$/i
const ORDINAL = /^(?:st|nd|rd|th)\b/i
// Said as a limit or a round figure, not a value a cell must hold.
const BOUND =
  /(?:\b(?:below|under|less than|lower than|fewer than|at most|up to|within|no more than|above|over|more than|greater than|higher than|at least|exceed(?:s|ed|ing)?)|[<>≤≥])\s*$/i
const APPROX = /(?:\b(?:about|around|approximately|roughly|nearly|almost|some)|[~∼≈])\s*$/i
// "27.3%" and both ends of "2.2-6.4%".
const PERCENT = /^\s?(?:[-–]\s?\d[\d.]*\s?)?%/
// Another table or figure the sentence names: "Table V", "Tables II and III", "Fig. 4".
const NAMED = /\b(?:[Tt]ab(?:le)?(s)?|TABLE(S)?|[Ff]ig(?:ure)?(s)?|FIG(?:URE)?(S)?)\.?\s*([IVXLC]+|\d+[a-z]?)\b/g
// A count of what was run or used, as "100-256 runs" or "8 GPUs": the setup, not a value read off the object.
const COUNT =
  /^(?:\s?[-–]\s?\d[\d,.]*)?\s?(?:runs?|campaigns?|trials?|seeds?|repetitions?|iterations?|epochs?|steps?|nodes?|GPUs?|CPUs?|cores?|machines?|workers?|users?|participants?|samples?|examples?|images?|documents?|papers?|tasks?|queries|prompts?|sessions?|jobs?)\b/i
// A parse that ran a table's lines together leaves names too long to say.
const clip = (name: string) => (name.length > 48 ? `${name.slice(0, 46).trimEnd()}…` : name)
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
/** "24 , 846" as the PDF spaces a grouped number: one value. */
const grouped = (text: string) => text.replace(/\b(\d{1,3}) , (?=\d{3}\b)/g, '$1,')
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
  /** A limit or a round figure: checked, never flagged. */
  loose: boolean
  /** Rounded to whole units as said ("about 24"). */
  approx: boolean
  percent: boolean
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
    const approx = APPROX.test(before)
    const percent = PERCENT.test(after)
    const count = COUNT.test(after) || /\bn\s?=\s?$/i.test(before)
    out.push({ text: m[0], value: v, start, telling, times, count, loose: approx || BOUND.test(before), approx, percent })
  }
  return out
}

/** A cell as it prints: "( BLOCKED )" and "n =38 )", spaced so by the PDF's text, close up again. */
const closed = (cell: string) => cell.replace(/([([]) +/g, '$1').replace(/ +([)\]])/g, '$1').replace(/(\w) ?= ?(?=\w)/g, '$1 = ')

/** A pipe table read into a head (one name per column) and rows of cells. */
export function readTable(text: string): ReadTable | null {
  const cells = pipeTable(grouped(unspaced(text)))?.map((r) => r.map(closed))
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
  const sentences = grouped(unspaced(text.replace(/^#+\s+/, ''))).split(/(?<=[.!?])\s+(?=[A-Z(["“])/)
  const hit = exact ? sentences.filter((s) => exact.test(s)) : []
  return hit.length ? hit : sentences.filter((s) => loose.test(s)).slice(0, 1)
}

/** The sentence also points to another table or figure, whose numbers it may be giving. */
function shared(sentence: string, object: ObjectEntry): boolean {
  for (const m of sentence.matchAll(NAMED)) {
    const kind = /^t/i.test(m[0]) ? 'table' : 'figure'
    const many = m.slice(1, 5).some(Boolean)
    if (many || kind !== object.kind || m[5] !== object.number) return true
  }
  return false
}

/** Cells that hold the number to more places than the text gives it: "28.3" for 28.251, "about 24" for 23.915. */
function rounded(t: Token, cells: Map<string, Cell[]>): Cell[] | null {
  const places = t.text.split('.')[1]?.length ?? 0
  if (!places && !t.approx) return null
  const target = Number(t.value)
  const hit = [...cells].filter(([v]) => (v.split('.')[1]?.length ?? 0) > places && Number(Number(v).toFixed(places)) === target)
  return hit.length ? hit.flatMap(([, at]) => at) : null
}

/** "24,846 ± 6,783": the mean and spread a cell gives, for the variation as a percentage. */
const SPREAD = /(\d[\d,]*(?:\.\d+)?)\s*±\s*(\d[\d,]*(?:\.\d+)?)/g

/** The closest difference, or for a ratio the closest quotient, of a quoted cell and another in
 *  its row or column. A percentage may be one number of the sentence over another, the change
 *  between them, or a cell's spread over its mean. */
// What may join numbers said as one set: units, a slash, "vs.", "to", "from", "and".
const JOIN =
  /^[\s()[\]/,×%–—-]*(?:(?:vs|versus|and|or|to|from|ms|µs|us|ns|s|sec|min|h|[kmgt]i?b(?:\/s)?|[kmg]hz|x|times)\b\.?[\s()[\]/,×%–—-]*)*$/i

/** The numbers of a sentence in the sets they are said in, each number to its set. */
function together(text: string, nums: readonly Token[]): Map<Token, Token[]> {
  const sets = new Map<Token, Token[]>()
  let set: Token[] = []
  nums.forEach((t, i) => {
    const prev = nums[i - 1]
    if (prev && !JOIN.test(text.slice(prev.start + prev.text.length, t.start))) set = []
    set.push(t)
    sets.set(t, set)
  })
  return sets
}

function workedOut(n: Token, found: Num[], table: ReadTable, said: Token[], known: readonly string[]): string | null {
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
  if (!n.percent) {
    if (!best && !n.text.includes('.')) consider(...summed(target, table))
    // The difference of two numbers the sentence has already found or worked out: "missing 10".
    for (const a of known)
      for (const b of known) if (!best && Number(a) > Number(b) && !n.times) consider(Number(a) - Number(b), `${a} − ${b}`)
    return best?.[1] ?? null
  }
  const operands = [...new Set([...found.map((f) => f.value), ...said.filter((t) => t !== n && !t.percent).map((t) => t.value)])]
  for (const a of operands)
    for (const b of operands) {
      const [x, y] = [Number(a), Number(b)]
      if (a === b || !y) continue
      consider((x / y) * 100, `${a} ÷ ${b}`)
      consider((Math.abs(x - y) / y) * 100, `(${x > y ? `${a} − ${b}` : `${b} − ${a}`}) ÷ ${b}`)
    }
  for (const row of table.rows)
    for (const cell of row)
      for (const [, mean, spread] of cell.matchAll(SPREAD)) {
        const [m, d] = [Number(value(mean!)), Number(value(spread!))]
        if (m) consider((d / m) * 100, `${spread} ÷ ${mean}`)
      }
  return best?.[1] ?? null
}

/** A row's whole numbers under one head that spans columns ("detections" over "2 s", "5 s"…),
 *  summed: the total the text may give, as [sum, "8 + 18 + 18 + 18"], else [NaN, ""]. */
function summed(target: number, table: ReadTable): [number, string] {
  for (const row of table.rows)
    for (let c = 1; c < row.length; ) {
      let end = c
      while (end < row.length && table.head[end] === table.head[c]) end++
      const parts = row.slice(c, end).map((text) => text.trim())
      if (end - c > 1 && table.head[c] && parts.every((p) => /^\d+$/.test(p))) {
        const sum = parts.reduce((a, p) => a + Number(p), 0)
        if (sum === target) return [sum, parts.join(' + ')]
      }
      c = end
    }
  return [Number.NaN, '']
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
      const sets = together(powers(sentence), nums)
      const others = shared(sentence, object)
      const checked = new Map<Token, Num>()
      for (const t of nums) {
        const at = cells ? (cells.get(t.value) ?? rounded(t, cells)) : null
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
          const from = workedOut(t, found, table!, nums, [...found, ...[...checked.values()].filter((c) => c.check === 'worked')].map((c) => c.value))
          // A set of two or more numbers no cell holds, said beside numbers the table does
          // hold, gives another measure ("I/O latency (7.5/1.7 ms vs. 1.9/0.8 ms)"), not a misquote.
          const set = sets.get(t)!
          const aside = found.length > 0 && set.length > 1 && !set.some((u) => checked.get(u)?.check === 'in')
          if (!from && (t.loose || t.percent || others || aside)) continue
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
