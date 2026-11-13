// Where a span's marks sit: the nearer gutter of its page, at the span's height.
// Pure so the rule can be tested without a page on screen.
import type { SpanBox } from './highlight'
import type { SpanMark } from './layers'

export type GutterSide = 'left' | 'right'

export interface GutterRow {
  spanId: string
  side: GutterSide
  /** CSS pixels from the page top at the current scale. */
  top: number
  visible: SpanMark[]
  overflow: SpanMark[]
}

export interface PlacementOptions {
  scale: number
  /** Vertical room one mark takes, in CSS pixels. */
  rowHeight: number
  /** Most marks a row shows; a row one over the limit still gets a +n in its place. */
  maxVisible: number
  /** Marks stack top to bottom rather than side by side (narrow layouts). */
  stacked?: boolean
}

/** How a row fits a gutter: as many cells as fit across it, the last one a +n when crowded; where not even two fit, they stack down it. */
export function gutterFit(gutter: number, cell: number, compact = false): Pick<PlacementOptions, 'maxVisible' | 'stacked'> {
  const across = Math.floor(gutter / cell)
  const stacked = compact || across < 2
  return { maxVisible: stacked ? 1 : across, stacked }
}

// A span wider than this share of the page runs across both columns.
const FULL_WIDTH_SHARE = 0.6

export function gutterSide(box: Pick<SpanBox, 'left' | 'width'>, pageWidth: number): GutterSide {
  if (box.width > pageWidth * FULL_WIDTH_SHARE) return 'right'
  return box.left + box.width / 2 < pageWidth / 2 ? 'left' : 'right'
}

/** Rows for one page. Marks on unknown spans are dropped; crowded rows slide down instead of overlapping. */
export function placeMarks(
  marks: readonly SpanMark[],
  boxes: readonly SpanBox[],
  pageWidth: number,
  options: PlacementOptions,
): GutterRow[] {
  const bySpan = new Map<string, SpanMark[]>()
  for (const mark of marks) {
    const list = bySpan.get(mark.spanId) ?? []
    // Two layers can say the same thing about one span (a quote not found): say it once.
    if (list.some((m) => m.shape === mark.shape && m.label === mark.label)) continue
    list.push(mark)
    bySpan.set(mark.spanId, list)
  }
  const placed = boxes
    .filter((box) => bySpan.has(box.spanId))
    .sort((a, b) => a.top - b.top || a.seq - b.seq)
  const floor: Record<GutterSide, number> = { left: 0, right: 0 }
  return placed.map((box) => {
    const all = bySpan.get(box.spanId) ?? []
    const shown = all.length > options.maxVisible ? Math.max(1, options.maxVisible - 1) : all.length
    const side = gutterSide(box, pageWidth)
    const top = Math.max(box.top * options.scale, floor[side])
    const overflow = all.slice(shown)
    const cells = options.stacked ? shown + (overflow.length ? 1 : 0) : 1
    floor[side] = top + options.rowHeight * cells
    return { spanId: box.spanId, side, top, visible: all.slice(0, shown), overflow }
  })
}
