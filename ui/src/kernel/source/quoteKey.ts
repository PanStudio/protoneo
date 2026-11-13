// A quote's letters and digits, folded, so the same words match across line-end
// hyphens, ligatures, spacing and typographic quotes. Text only: what a room
// needs to tell whether a span holds a quote, without the page geometry.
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

/** True when `quote` is in `text` once both are folded. */
export function quoteIn(text: string, quote: string): boolean {
  const q = quoteKey(quote)
  return q.length > 0 && quoteKey(text).includes(q)
}
