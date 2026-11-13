// Guarded View Transitions API helper for route and stage transitions.
export function withViewTransition(update: () => void | Promise<void>): void {
  if (typeof document === 'undefined' || typeof window === 'undefined') {
    void update()
    return
  }
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    void update()
    return
  }
  const doc = document as Document & {
    startViewTransition?: (cb: () => void | Promise<void>) => { finished: Promise<void> }
  }
  if (typeof doc.startViewTransition === 'function') {
    try {
      doc.startViewTransition(update)
      return
    } catch {
      // Fallback if transition cannot start in current document state.
    }
  }
  void update()
}
