// Pure mapping from what the browser reports about a text selection to a
// passage: the spans it touches, its quote, and what to paint on each page.
import type { SpanBox } from './highlight'
import type { PassageSelection } from './layers'

export interface ClientBox {
  left: number
  top: number
  right: number
  bottom: number
}

/** A page's box in client pixels, with its current scale. */
export interface PageFrame extends ClientBox {
  page: number
  scale: number
}

/** A box in PDF points on one page, top-left origin. */
export interface PageBox {
  left: number
  top: number
  width: number
  height: number
}

/**
 * Selected text as one line: breaks become spaces and a word split across lines
 * joins up. A compound broken at its own hyphen (at-least-\nonce) keeps it.
 */
export function normalizeQuote(text: string): string {
  return text
    .replace(/([\p{L}-]*\p{L})-\s*\n\s*(?=\p{Ll})/gu, (_, head: string) => (head.includes('-') ? `${head}-` : head))
    .replace(/\s+/g, ' ')
    .trim()
}

function frameAt(frames: readonly PageFrame[], x: number, y: number): PageFrame | null {
  return frames.find((f) => x >= f.left && x <= f.right && y >= f.top && y <= f.bottom) ?? null
}

/** Client rects as boxes in page points, grouped by page. Empty rects are noise from line breaks. */
export function rectsByPage(rects: readonly ClientBox[], frames: readonly PageFrame[]): Map<number, PageBox[]> {
  const out = new Map<number, PageBox[]>()
  for (const r of rects) {
    if (r.right - r.left < 0.5 || r.bottom - r.top < 0.5) continue
    const frame = frameAt(frames, (r.left + r.right) / 2, (r.top + r.bottom) / 2)
    if (!frame) continue
    const list = out.get(frame.page) ?? []
    list.push({
      left: (r.left - frame.left) / frame.scale,
      top: (r.top - frame.top) / frame.scale,
      width: (r.right - r.left) / frame.scale,
      height: (r.bottom - r.top) / frame.scale,
    })
    out.set(frame.page, list)
  }
  return out
}

/** Joins runs on one line, so a tint painted over them has no darker seams where they overlap. */
export function mergeLines(boxes: readonly PageBox[]): PageBox[] {
  const out: PageBox[] = []
  for (const box of [...boxes].sort((a, b) => a.top - b.top || a.left - b.left)) {
    const last = out.find((o) => {
      const overlap = Math.min(o.top + o.height, box.top + box.height) - Math.max(o.top, box.top)
      const gap = box.left - (o.left + o.width)
      return overlap > Math.min(o.height, box.height) / 2 && gap < box.height && box.left + box.width > o.left
    })
    if (!last) {
      out.push({ ...box })
      continue
    }
    const right = Math.max(last.left + last.width, box.left + box.width)
    const bottom = Math.max(last.top + last.height, box.top + box.height)
    last.left = Math.min(last.left, box.left)
    last.top = Math.min(last.top, box.top)
    last.width = right - last.left
    last.height = bottom - last.top
  }
  return out
}

// A text run's box is taller than its ink, so a run can graze the span on the
// next line. Touching means sharing a real part of the line's height.
function touches(span: SpanBox, box: PageBox): boolean {
  const across = Math.min(span.left + span.width, box.left + box.width) - Math.max(span.left, box.left)
  const down = Math.min(span.top + span.height, box.top + box.height) - Math.max(span.top, box.top)
  return across > 1 && down >= Math.min(span.height, box.height) * 0.4
}

export function passageFrom(
  text: string,
  rects: readonly ClientBox[],
  frames: readonly PageFrame[],
  spans: ReadonlyMap<number, readonly SpanBox[]>,
): { selection: PassageSelection; highlight: Map<number, PageBox[]> } {
  const byPage = rectsByPage(rects, frames)
  const hit = new Map<string, number>()
  for (const [page, boxes] of byPage) {
    for (const span of spans.get(page) ?? []) {
      if (boxes.some((box) => touches(span, box))) hit.set(span.spanId, span.seq)
    }
  }
  const highlight = new Map([...byPage].map(([page, boxes]) => [page, mergeLines(boxes)]))
  const quote = normalizeQuote(text)
  return {
    selection: {
      spanIds: [...hit.entries()].sort((a, b) => a[1] - b[1]).map(([id]) => id),
      quote: quote || null,
      page: byPage.size ? Math.min(...byPage.keys()) : null,
    },
    highlight,
  }
}

/** The tightest span under a point in page points; spans nest, so the smallest box is the one meant. */
export function spanAtPoint(spans: readonly SpanBox[], x: number, y: number): SpanBox | null {
  let best: SpanBox | null = null
  for (const s of spans) {
    if (x < s.left || x > s.left + s.width || y < s.top || y > s.top + s.height) continue
    if (!best || s.width * s.height < best.width * best.height) best = s
  }
  return best
}
