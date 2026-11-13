// Moving the PDF pane to a place: a box on a page, or a point of a page. Moves
// only the pane. scrollIntoView would also nudge any scrolling ancestor, which a
// parent placing the surface under its own chrome does not expect.
import { nextTick, type Ref } from 'vue'
import type { PageBox } from './selection'

export function smooth(): ScrollBehavior {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
}

/** The smallest box around `boxes`. */
export function around(boxes: readonly PageBox[]): PageBox {
  const left = Math.min(...boxes.map((b) => b.left))
  const top = Math.min(...boxes.map((b) => b.top))
  const right = Math.max(...boxes.map((b) => b.left + b.width))
  const bottom = Math.max(...boxes.map((b) => b.top + b.height))
  return { left, top, width: right - left, height: bottom - top }
}

export function usePdfScroll(scroller: Ref<HTMLElement | null>, stage: Ref<HTMLElement | null>, scale: Ref<number>, gutter: number) {
  function sheet(page: number): HTMLElement | null {
    return stage.value?.querySelector<HTMLElement>(`[data-sheet="${page}"]`) ?? null
  }

  /** Scrolls so `y` points down page `page` sits `lead` pixels below the top edge. */
  async function revealAt(page: number, y: number, behavior = smooth(), lead = 16): Promise<void> {
    await nextTick()
    const el = sheet(page)
    if (!el || !scroller.value) return
    const delta = el.getBoundingClientRect().top - scroller.value.getBoundingClientRect().top
    scroller.value.scrollBy({ top: delta + y * scale.value - lead, behavior })
  }

  /** Scrolls a box of a page (points, top-left origin) to the middle of the view, or its top when it is taller. */
  async function revealBox(pageNumber: number, at: PageBox, block: 'center' | 'start' = 'center', behavior = smooth()): Promise<void> {
    await nextTick()
    const el = sheet(pageNumber)
    if (!el || !scroller.value) return
    const page = el.getBoundingClientRect()
    const box = scroller.value.getBoundingClientRect()
    const s = scale.value
    const r = { top: page.top + at.top * s, height: at.height * s, left: page.left + gutter + at.left * s, width: at.width * s }
    const start = block === 'start' || r.height > box.height
    const top = r.top - box.top - (start ? 16 : (box.height - r.height) / 2)
    const left = r.left < box.left || r.left + r.width > box.right ? r.left - box.left - gutter : 0
    scroller.value.scrollBy({ top, left, behavior })
  }

  return { revealAt, revealBox }
}
