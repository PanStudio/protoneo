// Where a quote sits on a PDF page: the cited words found among the page's text
// runs, as one box per line. Matching keeps only letters and digits, so line-end
// hyphens, ligatures, spacing and typographic quotes do not hide a quote, and a
// quote whose middle differs (a symbol the parser read another way) is still
// placed by its two ends.
import type { PDFPageProxy } from './pdf'
import { fold, quoteKey } from './quoteKey'
import { mergeLines, type PageBox } from './selection'

export { quoteIn, quoteKey } from './quoteKey'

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

function place(runs: readonly TextRun[], quote: string, toView: ToView): PageBox[] | null {
  const starts: number[] = []
  let text = ''
  for (const run of runs) {
    starts.push(text.length)
    text += `${run.str} `
  }
  const folded = fold(text)
  const hit = findKey(folded.key, quoteKey(quote))
  if (!hit) return null
  const first = folded.at[hit[0]]!
  const last = folded.at[hit[1] - 1]!
  const boxes: PageBox[] = []
  runs.forEach((run, i) => {
    const start = starts[i]!
    const end = start + run.str.length
    if (end <= first || start > last) return
    const from = Math.max(first, start) - start
    const to = Math.min(last + 1, end) - start
    const box = runBox(run, from, to, toView)
    if (box) boxes.push(box)
  })
  return boxes.length ? mergeLines(boxes) : null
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

/** The quote's line boxes on a rendered PDF page, or null when its words are not there. */
export async function quoteOnPage(page: PDFPageProxy, quote: string, within: PageBox | null): Promise<PageBox[] | null> {
  const viewport = page.getViewport({ scale: 1 })
  const toView: ToView = (x, y) => viewport.convertToViewportPoint(x, y) as [number, number]
  try {
    return placeQuote(await runsOf(page), quote, toView, within)
  } catch {
    texts.delete(page)
    return null
  }
}
