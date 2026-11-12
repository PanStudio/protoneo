// Where pages sit in a column, from their sizes alone. The PDF pane mounts only
// the pages near the view and places margin notes by these numbers, so scrolling
// never has to ask the DOM where anything is.

export interface PageSize {
  /** Points at scale 1. */
  width: number
  height: number
}

export interface PageWindow {
  from: number
  to: number
}

/** The top of each page in CSS pixels from the first page's top, pages `gap` pixels apart. */
export function pageTops(sizes: readonly PageSize[], scale: number, gap: number): number[] {
  const tops: number[] = []
  let y = 0
  for (const size of sizes) {
    tops.push(y)
    y += size.height * scale + gap
  }
  return tops
}

/** The page, from 1, whose slot holds `y`. The gap after a page belongs to it; above the first, the first. */
export function pageAt(tops: readonly number[], y: number): number {
  let lo = 0
  let hi = tops.length - 1
  if (hi < 0) return 0
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if (tops[mid]! <= y) lo = mid
    else hi = mid - 1
  }
  return lo + 1
}

/** The pages to keep mounted: those between `top` and `bottom`, and `ahead` more on each side. */
export function pageWindow(tops: readonly number[], top: number, bottom: number, ahead: number): PageWindow {
  if (!tops.length) return { from: 1, to: 0 }
  return { from: Math.max(1, pageAt(tops, top) - ahead), to: Math.min(tops.length, pageAt(tops, bottom) + ahead) }
}
