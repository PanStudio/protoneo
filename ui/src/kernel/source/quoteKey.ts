// A quote's letters and digits, folded, so the same words match across line-end
// hyphens, ligatures, spacing and typographic quotes; an ellipsis splits it into
// pieces found in order. Text only: what a room needs to tell whether a span
// holds a quote, without the page geometry.
const KEEP = /[\p{L}\p{N}]/u

/** Letters and digits, folded, each with the code unit of `text` it came from. */
export function fold(text: string): { key: string; at: number[] } {
  let key = ''
  const at: number[] = []
  for (let i = 0; i < text.length; ) {
    const ch = String.fromCodePoint(text.codePointAt(i)!)
    for (const c of ch.normalize('NFKC').toLowerCase()) {
      if (KEEP.test(c)) {
        key += c
        at.push(i)
      }
    }
    i += ch.length
  }
  return { key, at }
}

export function quoteKey(text: string): string {
  return fold(text).key
}

// An ellipsis, bracketed or not, marks words a quote leaves out (NFKC reads "…" as "...").
const GAP = /\s*[[(]?\s*\.{3,}\s*[\])]?\s*/u

/** The folded pieces of a quote, split where an ellipsis leaves words out. */
export function quotePieces(quote: string): string[] {
  return quote.normalize('NFKC').split(GAP).map(quoteKey).filter(Boolean)
}

/** True when `quote` is in `text` once both are folded: every piece, in order. */
export function quoteIn(text: string, quote: string): boolean {
  const pieces = quotePieces(quote)
  const key = quoteKey(text)
  let from = 0
  for (const piece of pieces) {
    const at = key.indexOf(piece, from)
    if (at < 0) return false
    from = at + piece.length
  }
  return pieces.length > 0
}

/**
 * A table row quoted from the parse, with each merged cell the parse repeats
 * across the columns it spans printed once, as on the page; null when the
 * quote is not such a row.
 */
export function printedRow(quote: string): string | null {
  let merged = false
  const lines = quote.split('\n').map((line) => {
    const t = line.trim()
    if (!t.startsWith('|')) return t
    const cells = t.replace(/^\||\|$/g, '').split('|').map((c) => c.trim())
    const once = cells.filter((c, i) => i === 0 || !quoteKey(c) || quoteKey(c) !== quoteKey(cells[i - 1]!))
    merged ||= once.length < cells.length
    return once.join(' ')
  })
  return merged ? lines.join('\n') : null
}
