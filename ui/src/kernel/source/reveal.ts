// Brings an element into view inside its own scrolling pane and moves nothing
// else. scrollIntoView would also nudge every scrolling ancestor, such as the
// split that holds the paper beside the review form.
export type RevealBlock = 'start' | 'center' | 'nearest'

/** The nearest ancestor of `el` that scrolls vertically; with `idle`, one that would, though its content fits now. */
export function paneOf(el: Element, idle = false): HTMLElement | null {
  for (let at = el.parentElement; at; at = at.parentElement) {
    const { overflowY } = getComputedStyle(at)
    if ((overflowY === 'auto' || overflowY === 'scroll') && (idle || at.scrollHeight > at.clientHeight)) return at
  }
  return null
}

export function revealInPane(el: Element | null | undefined, block: RevealBlock = 'center', behavior: ScrollBehavior = 'auto'): void {
  const pane = el && paneOf(el)
  if (!el || !pane) return
  const box = pane.getBoundingClientRect()
  const r = el.getBoundingClientRect()
  const margin = parseFloat(getComputedStyle(el).scrollMarginTop) || 0
  const top =
    block === 'start'
      ? r.top - box.top - margin
      : block === 'center'
        ? r.top - box.top - (box.height - r.height) / 2
        : r.top < box.top
          ? r.top - box.top - margin
          : r.bottom > box.bottom
            ? Math.min(r.bottom - box.bottom, r.top - box.top - margin)
            : 0
  if (Math.abs(top) >= 1) pane.scrollBy?.({ top, behavior })
}
