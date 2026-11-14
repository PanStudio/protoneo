// Highlight mapping: turns spans plus anchors into what each renderer draws.
// PDF pages get rectangles from span bboxes, Markdown gets non-overlapping
// text segments from char ranges, and LaTeX gets span ids per file line.
import type { Anchor, Span } from './adapters'
import type { SpanMark } from './layers'

export interface Mark {
  spanId: string
  anchorIds: string[]
  /** Worst citation status among the anchors on this span. */
  status: string | null
  focused: boolean
  /** Paints the span box in a soft token tint. */
  tint?: 'accent' | 'signal' | 'warn' | 'danger'
  /** Every mark on the span is hollow: drawn in pencil where text has no gutter for its glyph. */
  hollow?: boolean
}

export interface PageRect extends Mark {
  page: number
  /** CSS pixels at scale 1 (1 PDF point = 1 px), top-left origin. */
  left: number
  top: number
  width: number
  height: number
}

export interface TextSegment {
  text: string
  start: number
  mark: Mark | null
}

const STATUS_RANK: Record<string, number> = { verified: 0, not_checked: 1, partially_verified: 2, missing_span: 3, unverified: 4 }

function worst(a: string | null, b: string): string {
  if (a === null) return b
  return (STATUS_RANK[b] ?? 1) > (STATUS_RANK[a] ?? 1) ? b : a
}

/** Anchors grouped by span id, plus the anchors whose span is unknown. */
export function anchorIndex(spans: readonly Span[], anchors: readonly Anchor[]) {
  const known = new Set(spans.map((s) => s.spanId))
  const bySpan = new Map<string, Anchor[]>()
  const unresolved: Anchor[] = []
  for (const anchor of anchors) {
    if (!known.has(anchor.span_id)) {
      unresolved.push(anchor)
      continue
    }
    const list = bySpan.get(anchor.span_id) ?? []
    list.push(anchor)
    bySpan.set(anchor.span_id, list)
  }
  return { bySpan, unresolved }
}

/**
 * Spans worth drawing: every anchored span and the focused span. Other spans
 * stay clickable in the renderers but carry no highlight.
 */
export function marks(spans: readonly Span[], anchors: readonly Anchor[], focusSpanId: string | null): Map<string, Mark> {
  const { bySpan } = anchorIndex(spans, anchors)
  const out = new Map<string, Mark>()
  for (const span of spans) {
    const list = bySpan.get(span.spanId) ?? []
    const focused = span.spanId === focusSpanId
    if (list.length === 0 && !focused) continue
    out.set(span.spanId, {
      spanId: span.spanId,
      anchorIds: list.map((a) => a.id),
      status: list.reduce<string | null>((acc, a) => worst(acc, a.status), null),
      focused,
    })
  }
  return out
}

/**
 * The text renderers' marks from a surface's layer marks, one per span. Text has
 * no gutter for the glyphs, so the span carries what a page draws beside it: the
 * strongest tint among its marks, as a page paints its box, and whether every
 * mark on it is hollow, a quote not checked or not found, drawn in pencil.
 */
export function layerMarks(layer: readonly SpanMark[], focusSpanId: string | null): Map<string, Mark> {
  const out = new Map<string, Mark>()
  for (const m of layer) {
    const had = out.get(m.spanId)
    const tint = (TINT_RANK[m.tint ?? ''] ?? 0) > (TINT_RANK[had?.tint ?? ''] ?? 0) ? m.tint : had?.tint
    out.set(m.spanId, {
      spanId: m.spanId,
      anchorIds: [...(had?.anchorIds ?? []), m.id],
      status: null,
      focused: m.spanId === focusSpanId,
      ...(tint ? { tint } : {}),
      hollow: !!m.hollow && (had?.hollow ?? true),
    })
  }
  if (focusSpanId && !out.has(focusSpanId)) out.set(focusSpanId, { spanId: focusSpanId, anchorIds: [], status: null, focused: true })
  return out
}

const TINT_RANK: Record<string, number> = { accent: 1, signal: 2, warn: 3, danger: 4 }

/** A span's box on its page, in points at scale 1 with a top-left origin. */
export interface SpanBox {
  spanId: string
  seq: number
  left: number
  top: number
  width: number
  height: number
}

/** Every located span per page, for hit-testing and placing marks. */
export function spanBoxes(
  spans: readonly Span[],
  pageHeights: ReadonlyMap<number, number>,
  origin: 'top_left' | 'bottom_left' = 'top_left',
): Map<number, SpanBox[]> {
  const out = new Map<number, SpanBox[]>()
  for (const span of spans) {
    const { page, bbox } = span.locator
    if (page === null || bbox === null) continue
    const [x0, y0, x1, y1] = bbox
    const height = pageHeights.get(page) ?? 0
    const box: SpanBox = {
      spanId: span.spanId,
      seq: span.seq,
      left: Math.min(x0, x1),
      top: origin === 'top_left' ? Math.min(y0, y1) : height - Math.max(y0, y1),
      width: Math.abs(x1 - x0),
      height: Math.abs(y1 - y0),
    }
    const list = out.get(page) ?? []
    list.push(box)
    out.set(page, list)
  }
  return out
}

/** Rectangles per page for spans with a page and bbox. */
export function pageRects(
  spans: readonly Span[],
  markMap: ReadonlyMap<string, Mark>,
  pageHeights: ReadonlyMap<number, number>,
  origin: 'top_left' | 'bottom_left' = 'top_left',
): Map<number, PageRect[]> {
  const out = new Map<number, PageRect[]>()
  for (const span of spans) {
    const { page, bbox } = span.locator
    const mark = markMap.get(span.spanId)
    if (!mark || page === null || bbox === null) continue
    const [x0, y0, x1, y1] = bbox
    const height = pageHeights.get(page) ?? 0
    const top = origin === 'top_left' ? Math.min(y0, y1) : height - Math.max(y0, y1)
    const rect: PageRect = {
      ...mark,
      page,
      left: Math.min(x0, x1),
      top,
      width: Math.abs(x1 - x0),
      height: Math.abs(y1 - y0),
    }
    const list = out.get(page) ?? []
    list.push(rect)
    out.set(page, list)
  }
  return out
}

/**
 * Splits `text` into segments on span char ranges. Every located span becomes
 * its own segment so it can be clicked; overlaps are clipped to the earlier
 * span and ranges past the end of the text are dropped.
 */
export function textSegments(
  text: string,
  spans: readonly Span[],
  markMap: ReadonlyMap<string, Mark>,
): (TextSegment & { spanId: string | null })[] {
  const ranges = spans
    .filter((s) => s.locator.charStart !== null && s.locator.charEnd !== null)
    .map((s) => ({ spanId: s.spanId, start: s.locator.charStart!, end: Math.min(s.locator.charEnd!, text.length) }))
    .filter((r) => r.start < r.end)
    .sort((a, b) => a.start - b.start || b.end - a.end)
  const out: (TextSegment & { spanId: string | null })[] = []
  let cursor = 0
  for (const range of ranges) {
    const start = Math.max(range.start, cursor)
    if (start >= range.end) continue
    if (start > cursor) out.push({ text: text.slice(cursor, start), start: cursor, mark: null, spanId: null })
    out.push({ text: text.slice(start, range.end), start, mark: markMap.get(range.spanId) ?? null, spanId: range.spanId })
    cursor = range.end
  }
  if (cursor < text.length) out.push({ text: text.slice(cursor), start: cursor, mark: null, spanId: null })
  return out
}

/** For one file: 1-based line number to the spans covering it. */
export function lineSpans(file: string, spans: readonly Span[]): Map<number, string[]> {
  const out = new Map<number, string[]>()
  for (const span of spans) {
    const { file: f, lineStart, lineEnd } = span.locator
    if (f !== file || lineStart === null) continue
    for (let line = lineStart; line <= (lineEnd ?? lineStart); line++) {
      const list = out.get(line) ?? []
      list.push(span.spanId)
      out.set(line, list)
    }
  }
  return out
}
