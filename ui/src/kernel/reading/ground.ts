// A citation opened in the room: its span brought into view with the quoted words
// painted on the page. When the words are in neither the page nor the stored
// span, the room says so plainly and shows the quote itself, so a quote the
// source does not hold is never taken for the source's words.
import { nextTick, shallowRef, watch } from 'vue'
import type { Span } from '../source/adapters'
import { quoteIn } from '../source/quoteKey'

export interface Unplaced {
  quote: string
  page: number | null
  /** The cited span is in the source; only the words are not. */
  known: boolean
}

interface Store {
  status: string
  spans: readonly Span[]
}

interface Surface {
  ground(spanId: string, quote: string): Promise<boolean>
}

export function useGround(store: () => Store, surface: () => Surface | null | undefined) {
  const unplaced = shallowRef<Unplaced | null>(null)
  let asked = 0

  function loaded(): Promise<void> {
    const done = (s: string) => s === 'ready' || s === 'error'
    if (done(store().status)) return Promise.resolve()
    return new Promise((resolve) => {
      const stop = watch(() => store().status, (s) => done(s) && (stop(), resolve()))
    })
  }

  /** `ready` runs once a source that was still loading has its spans, unless a newer request came first. */
  async function ground(spanId: string, quote: string, ready?: () => void): Promise<void> {
    const ask = ++asked
    const waited = store().status !== 'ready'
    unplaced.value = null
    await loaded()
    if (waited && ask === asked) ready?.()
    await nextTick()
    const found = (await surface()?.ground(spanId, quote)) ?? false
    if (ask !== asked || found) return
    const span = store().spans.find((s) => s.spanId === spanId)
    if (span && quoteIn(span.text, quote)) return
    unplaced.value = { quote, page: span?.locator.page ?? null, known: !!span }
  }

  /** Puts the notice away, and with it any answer still on its way. */
  function dismiss(): void {
    asked++
    unplaced.value = null
  }

  /** The quote, when the stored span holds its words; a passage in hand only ever holds the source's own. */
  function held(spanId: string, quote: string | null): string | null {
    const span = store().spans.find((s) => s.spanId === spanId)
    return quote && span && quoteIn(span.text, quote) ? quote : null
  }

  return { unplaced, ground, dismiss, held }
}
