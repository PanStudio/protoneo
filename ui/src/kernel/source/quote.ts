// Where a quote sits on a PDF page: the cited words found among the page's text
// runs, as one box per line. Matching keeps only letters and digits, so line-end
// hyphens, ligatures, spacing and typographic quotes do not hide a quote, and a
// quote whose middle differs (a symbol the parser read another way) is still
// placed by its two ends. A quote that leaves words out ("A ... B") is placed
// piece by piece, in order, with the words it leaves out unpainted. A long
// quote not on the cited span's page is looked for on the pages either side,
// where the span before or after it, which the quote may run into, sits, and
// then as running off the foot of one page onto the next. A paragraph a figure
// breaks into is read on past it.
import type { PDFPageProxy } from './pdf'
import { fold, printedRow, quotePieces } from './quoteKey'
import { mergeLines, type PageBox } from './selection'

export { printedRow, quoteIn, quoteKey, quotePieces } from './quoteKey'

export interface TextRun {
  str: string
  /** PDF user space: the baseline's start, the advance width and the font height. */
  x: number
  y: number
  width: number
  height: number
}

/** Maps a point in PDF user space to the page at scale 1, top-left origin. */
export type ToView = (x: number, y: number) => [number, number]

/** Below this many letters and digits a quote could sit anywhere, so it is not placed. */
const SHORTEST = 4
/** The two ends a quote is placed by when the whole does not match. */
const END = 20
/** Long enough to look for beyond the cited span's page: these words do not recur by chance. */
const SURE = 24
/** How far past one piece of a quote the next may start: a passage, not a page. */
const LEAP = 1500
const ASCENT = 0.85
const DESCENT = 0.2

/** Where the folded quote sits in the folded text, as [start, end), or null. */
export function findKey(key: string, quote: string): [number, number] | null {
  if (quote.length < SHORTEST) return null
  const whole = key.indexOf(quote)
  if (whole >= 0) return [whole, whole + quote.length]
  if (quote.length < END * 2 + 8) return null
  const head = key.indexOf(quote.slice(0, END))
  if (head < 0) return null
  // Of the places the tail occurs, the one nearest where the quote's length says it ends.
  const tail = quote.slice(-END)
  const expected = head + quote.length - END
  let best = -1
  for (let at = key.indexOf(tail, head + END); at >= 0 && at <= head + quote.length * 1.5 - END; at = key.indexOf(tail, at + 1)) {
    if (best < 0 || Math.abs(at - expected) < Math.abs(best - expected)) best = at
  }
  return best < 0 ? null : [head, best + END]
}

function findIn(key: string, piece: string, from: number, to: number): [number, number] | null {
  const hit = findKey(key.slice(from, to), piece)
  return hit && [hit[0] + from, hit[1] + from]
}

/** Where each piece of a quote sits in the folded text, in order, or null if any is missing. */
export function findPieces(key: string, pieces: readonly string[]): [number, number][] | null {
  const sure = pieces.filter((p) => p.length >= SHORTEST)
  if (!sure.length) return null
  for (let start = 0; ; ) {
    const first = findIn(key, sure[0]!, start, key.length)
    if (!first) return null
    const hits = [first]
    for (const piece of sure.slice(1)) {
      const after = hits[hits.length - 1]![1]
      const hit = findIn(key, piece, after, after + LEAP + piece.length * 2)
      if (!hit) break
      hits.push(hit)
    }
    if (hits.length === sure.length) return hits
    start = first[0] + 1
  }
}

function runBox(run: TextRun, from: number, to: number, toView: ToView): PageBox | null {
  const n = run.str.length
  if (!n || run.width <= 0 || to <= from) return null
  const x0 = run.x + (run.width * from) / n
  const x1 = run.x + (run.width * to) / n
  const [ax, ay] = toView(x0, run.y + run.height * ASCENT)
  const [bx, by] = toView(x1, run.y - run.height * DESCENT)
  return { left: Math.min(ax, bx), top: Math.min(ay, by), width: Math.abs(bx - ax), height: Math.abs(by - ay) }
}

function centerIn(run: TextRun, area: PageBox, toView: ToView, pad: number): boolean {
  const box = runBox(run, 0, run.str.length, toView)
  if (!box) return false
  const cx = box.left + box.width / 2
  const cy = box.top + box.height / 2
  return cx >= area.left - pad && cx <= area.left + area.width + pad && cy >= area.top - pad && cy <= area.top + area.height + pad
}

/** The runs' text, folded, with where each run starts in it. */
function joined(runs: readonly TextRun[]): { folded: ReturnType<typeof fold>; starts: number[] } {
  const starts: number[] = []
  let text = ''
  for (const run of runs) {
    starts.push(text.length)
    text += `${run.str} `
  }
  return { folded: fold(text), starts }
}

function place(runs: readonly TextRun[], quote: string, toView: ToView): PageBox[] | null {
  const pieces = quotePieces(quote)
  const row = printedRow(quote)
  return placePieces(runs, pieces, toView) ?? (row ? placePieces(runs, quotePieces(row), toView) : null) ?? broken(runs, pieces, toView)
}

/** A long quote a figure or table set into the column breaks: the words either side of it, in order. */
function broken(runs: readonly TextRun[], pieces: readonly string[], toView: ToView): PageBox[] | null {
  if (pieces.join('').length < SURE) return null
  const key = joined(runs).folded.key
  const split = splitAcross(key, key, pieces)
  return split ? placePieces(runs, [...split[0], ...split[1]], toView) : null
}

function placePieces(runs: readonly TextRun[], pieces: readonly string[], toView: ToView): PageBox[] | null {
  const { folded, starts } = joined(runs)
  const hits = findPieces(folded.key, pieces)
  if (!hits) return null
  const boxes: PageBox[] = []
  for (const [a, b] of hits) {
    const first = folded.at[a]!
    const last = folded.at[b - 1]!
    runs.forEach((run, i) => {
      const start = starts[i]!
      const end = start + run.str.length
      if (end <= first || start > last) return
      const box = runBox(run, Math.max(first, start) - start, Math.min(last + 1, end) - start, toView)
      if (box) boxes.push(box)
    })
  }
  return boxes.length ? mergeLines(boxes) : null
}

/**
 * A quote's pieces split where it runs off the foot of one page onto the next:
 * the most of it the first page holds, then the rest, which the second must.
 */
export function splitAcross(first: string, second: string, pieces: readonly string[]): [string[], string[]] | null {
  for (let i = 0; i < pieces.length; i++) {
    const piece = pieces[i]!
    let lo = 0
    for (let hi = piece.length; lo < hi; ) {
      const mid = (lo + hi + 1) >> 1
      if (first.includes(piece.slice(0, mid))) lo = mid
      else hi = mid - 1
    }
    if (lo === piece.length) continue
    // Fewer letters than a quote is placed by leave the whole piece to the second page.
    const cut = lo < SHORTEST ? 0 : lo
    const head = [...pieces.slice(0, i), piece.slice(0, cut)].filter(Boolean)
    const tail = [piece.slice(cut), ...pieces.slice(i + 1)]
    if (!head.length || tail[0]!.length < SHORTEST || !findPieces(first, head) || !findPieces(second, tail)) return null
    return [head, tail]
  }
  return null
}

/** A quote that runs from the foot of the first runs' page onto the second's: its line boxes on each. */
export function placeAcross(
  first: readonly TextRun[],
  second: readonly TextRun[],
  quote: string,
  toFirst: ToView,
  toSecond: ToView,
): [PageBox[], PageBox[]] | null {
  const split = splitAcross(joined(first).folded.key, joined(second).folded.key, quotePieces(quote))
  const head = split && placePieces(first, split[0], toFirst)
  const tail = split && placePieces(second, split[1], toSecond)
  return head && tail ? [head, tail] : null
}

/**
 * The line boxes of `quote` on a page, looked for first among the runs inside
 * `within` (the cited span's box, top-left points) and then on the whole page.
 */
export function placeQuote(runs: readonly TextRun[], quote: string, toView: ToView, within: PageBox | null = null): PageBox[] | null {
  if (within) {
    const inside = runs.filter((r) => centerIn(r, within, toView, 3))
    const found = inside.length ? place(inside, quote, toView) : null
    if (found) return found
  }
  return place(runs, quote, toView)
}

const texts = new WeakMap<PDFPageProxy, Promise<TextRun[]>>()

function runsOf(page: PDFPageProxy): Promise<TextRun[]> {
  let runs = texts.get(page)
  if (!runs) {
    runs = page.getTextContent().then((content) =>
      content.items.flatMap((item): TextRun[] => {
        if (!('str' in item) || !item.str) return []
        const [, , c, d, x, y] = item.transform as number[]
        return [{ str: item.str, x: x!, y: y!, width: item.width, height: item.height || Math.hypot(c!, d!) }]
      }),
    )
    texts.set(page, runs)
  }
  return runs
}

function toViewOf(page: PDFPageProxy): ToView {
  const viewport = page.getViewport({ scale: 1 })
  return (x, y) => viewport.convertToViewportPoint(x, y) as [number, number]
}

/** The quote's line boxes on a rendered PDF page, or null when its words are not there. */
export async function quoteOnPage(page: PDFPageProxy, quote: string, within: PageBox | null): Promise<PageBox[] | null> {
  try {
    return placeQuote(await runsOf(page), quote, toViewOf(page), within)
  } catch {
    texts.delete(page)
    return null
  }
}

async function quoteAcross(first: PDFPageProxy, second: PDFPageProxy, quote: string): Promise<[PageBox[], PageBox[]] | null> {
  try {
    return placeAcross(await runsOf(first), await runsOf(second), quote, toViewOf(first), toViewOf(second))
  } catch {
    texts.delete(first)
    texts.delete(second)
    return null
  }
}

/** The words of a quote painted on one page. */
export interface Placed {
  page: number
  boxes: PageBox[]
}

/**
 * Where a cited quote is painted, page by page: on the span's page (inside its
 * box, then anywhere on it), else on the page before or after, for a long quote
 * that runs in from the span beside the cited one, else across the span's page
 * and the next, or the one before and it, for a quote that runs over a page's foot.
 */
export async function quoteNear(
  pageOf: (page: number) => PDFPageProxy | undefined,
  page: number,
  quote: string,
  within: PageBox | null,
): Promise<Placed[] | null> {
  const own = pageOf(page)
  const here = own ? await quoteOnPage(own, quote, within) : null
  if (here) return [{ page, boxes: here }]
  if (quotePieces(quote).join('').length < SURE) return null
  for (const near of [page - 1, page + 1]) {
    const proxy = pageOf(near)
    const boxes = proxy ? await quoteOnPage(proxy, quote, null) : null
    if (boxes) return [{ page: near, boxes }]
  }
  for (const top of [page, page - 1]) {
    const [first, second] = [pageOf(top), pageOf(top + 1)]
    const both = first && second ? await quoteAcross(first, second, quote) : null
    if (both) return [{ page: top, boxes: both[0] }, { page: top + 1, boxes: both[1] }]
  }
  return null
}
