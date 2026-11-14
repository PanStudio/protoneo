// Whether the paper states a number a machine's line gives. The paper is read
// every way its extraction may have set a number ("2 . 7", "53 253", "16³", a
// range that lost its dash), so a number is called unstated only when no
// reading of the paper holds it. One the line marks as approximate counts when
// its passage rounds to it, and one worked out from its quote (a sum, a
// difference, a ratio given as "×") counts as stated there.

export interface PaperNumbers {
  /** Every value the paper holds, however it was set. */
  held: ReadonlySet<string>
  /** A passage's text, to work a number out from. */
  textOf: (spanId: string) => string
}

/** "1,024" and "1024.0" are one value. */
const value = (n: string) => n.replace(/,/g, '').replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '')
/** NFKC reads "16³" as 163, so a superscript is set apart first. */
const plain = (text: string) => text.replace(/[⁰¹²³⁴-⁹]+/g, (s) => ` ${s}`).normalize('NFKC')
const STRICT = /\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?/g
const MERGED = /(?<![\d.])(\d+)\.(\d+)\.(\d+)(?![\d.])/g

const closed = (text: string) => plain(text).replace(/(\d)\s+([.,])\s*(?=\d)/g, '$1$2')
const joined = (text: string) => text.replace(/(\d)[ \u00a0\u2009\u202f]{1,2}(?=\d{3}(?!\d))/g, '$1')

function readings(text: string): string[] {
  const out: string[] = []
  for (const form of [closed(text), joined(closed(text))]) {
    for (const [n] of form.matchAll(STRICT)) out.push(value(n))
    // "8.710.6" is 8.7-10.6 or 8.71-0.6: the dash fell somewhere in the middle digits.
    for (const [, a, mid, b] of form.matchAll(MERGED))
      for (let i = 1; i < mid!.length; i++) out.push(value(`${a}.${mid!.slice(0, i)}`), value(`${mid!.slice(i)}.${b}`))
  }
  return out
}

/** A fraction the paper gives ("0.956") is also the percentage a line may say (95.6%). */
function percent(v: string): string | null {
  const m = /^0\.(\d+)$/.exec(v)
  if (!m) return null
  const d = m[1]!.padEnd(2, '0')
  return value(`${d.slice(0, 2)}.${d.slice(2)}`).replace(/^0(?=\d)/, '')
}

const read = new WeakMap<object, PaperNumbers>()

/** The paper's numbers, read once for each list of its passages. */
export function paperNumbers(spans: readonly { spanId: string; text: string }[]): PaperNumbers {
  const known = read.get(spans)
  if (known) return known
  const held = new Set<string>()
  const text = new Map<string, string>()
  for (const s of spans) {
    text.set(s.spanId, s.text)
    for (const v of readings(s.text)) {
      held.add(v)
      const p = percent(v)
      if (p) held.add(p)
    }
  }
  const paper: PaperNumbers = { held, textOf: (id) => text.get(id) ?? '' }
  read.set(spans, paper)
  return paper
}

const FIGURE = /(?<![\p{L}\p{N}_.,^])(?<!\^[-−])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)/gu
const UNIT = /\s?(?:%|×|x(?!\p{L})|(?:[kmgtp]i?b|[kmg]bps|[kmg]hz|[mµμun]?s|min)(?!\p{L}))/iuy
const REFERENCE =
  /(?:\b(?:sections?|sec\.|secs\.|tables?|tab\.|figures?|figs?\.|eqs?\.|equations?|algorithms?|alg\.|listings?|appendix|refs?\.|lines?|pages?|pp?\.)|§|\[)\s*\(?(?:[\d.]+[a-z]?\)?\s*(?:,|;|and|or|to|-|–)\s*\(?)*$/i
const APPROXIMATE = /(?:[~∼≈]|\b(?:about|around|roughly|approximately|nearly|almost))\s*\$?$/i

interface Figure {
  surface: string
  value: string
  approximate: boolean
  times: boolean
}

/** The numbers a line states as quantities: decimals, numbers with a unit, and integers of three or more digits not a year or a reference. */
function figures(text: string): Figure[] {
  const out: Figure[] = []
  for (const m of text.matchAll(FIGURE)) {
    const raw = m[1]!
    const end = m.index + raw.length
    UNIT.lastIndex = end
    const unit = UNIT.exec(text)
    if (!unit && /\p{L}/u.test(text[end] ?? '')) continue
    const before = text.slice(Math.max(0, m.index - 80), m.index)
    if (REFERENCE.test(before) || /^\s*\]/.test(text.slice(end))) continue
    const digits = raw.replace(/,/g, '')
    if (!unit && !raw.includes('.') && (digits.length < 3 || (digits.length === 4 && +digits >= 1900 && +digits <= 2099))) continue
    out.push({ surface: (raw + (unit?.[0] ?? '')).trim(), value: value(raw), approximate: APPROXIMATE.test(before), times: !!unit && /[×x]/i.test(unit[0]) })
  }
  return out
}

const places = (v: string) => v.split('.')[1]?.length ?? 0
const near = (x: number, v: string, step: number) => Math.abs(x - +v) <= step / 2 + 1e-9

/** Figures of `text` the paper does not state, as the line writes them. `spanId` and `quote` are the passage the line rests on. */
export function unstated(text: string, paper: PaperNumbers, spanId: string, quote: string): string[] {
  const out: string[] = []
  let around: number[] | null = null
  let own: number[] | null = null
  for (const f of figures(text)) {
    if (paper.held.has(f.value) || out.includes(f.surface)) continue
    const step = 10 ** -places(f.value)
    if (f.approximate) {
      const coarse = places(f.value) ? step : 10 ** /0*$/.exec(f.value)![0].length
      around ??= [...new Set(readings(`${quote} ${paper.textOf(spanId)}`))].map(Number)
      if (around.some((h) => near(h, f.value, coarse))) continue
    }
    // Only the quote's own quantities, so an identifier ("p95") is never worked into one.
    own ??= [...new Set(figures(joined(closed(quote))).map((q) => +q.value))]
    const worked = own.some((a, i) =>
      own!.some((b, j) => i !== j && (near(a + b, f.value, step) || near(a - b, f.value, step) || (f.times && b !== 0 && near(a / b, f.value, step)))),
    )
    if (!worked) out.push(f.surface)
  }
  return out
}
