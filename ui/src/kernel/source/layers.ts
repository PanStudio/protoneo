// The source surface's layer and mark contract. An embedding view owns its
// layers and marks; the surface only draws them and reports interaction.
export type MarkShape =
  | 'claim' | 'question' | 'challenge' | 'answer' | 'concession' | 'note' | 'object' | 'finding' | 'entity'
  // The margin's three: a hatched tick for a citation, a diamond for a crux, a square for a quote not found.
  | 'tick' | 'diamond' | 'square'
  // The reader's own note: a dog-eared page, apart from the panel's notes.
  | 'memo'

export interface SourceLayer {
  id: string
  label: string
  on: boolean
  count: number
}

export interface SpanMark {
  id: string
  spanId: string
  layer: string
  shape: MarkShape
  /** A CSS var() reference, never a literal. */
  color: string
  /** The quote failed the check. */
  hollow?: boolean
  /** Withdrawn. */
  faded?: boolean
  /** Just arrived; draws once. */
  fresh?: boolean
  /** The words the mark cites, painted on the page when it is opened. */
  quote?: string | null
  /** Paints the span box. */
  tint?: 'accent' | 'signal' | 'warn' | 'danger'
  /** Plain text for tooltip and aria-label. */
  label: string
}

export interface PassageSelection {
  spanIds: string[]
  quote: string | null
  page: number | null
}

/** `defaults` with the on or off state this browser remembers for `storageKey`. */
export function rememberedLayers(storageKey: string, defaults: readonly SourceLayer[]): SourceLayer[] {
  let saved: Record<string, unknown> = {}
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(storageKey) ?? '{}')
    if (parsed && typeof parsed === 'object') saved = parsed as Record<string, unknown>
  } catch {
    // Storage may be blocked or hold junk; the defaults stand.
  }
  return defaults.map((layer) => {
    const on = saved[layer.id]
    return typeof on === 'boolean' ? { ...layer, on } : { ...layer }
  })
}

export function saveLayers(storageKey: string, layers: readonly SourceLayer[]): void {
  try {
    localStorage.setItem(storageKey, JSON.stringify(Object.fromEntries(layers.map((l) => [l.id, l.on]))))
  } catch {
    // The choice just lasts for this page view.
  }
}
