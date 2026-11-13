// Grounding a citation on the PDF: the span brought into view with the words it
// quotes painted on the page, as if the reader had selected them. Finding the
// words needs the page's text, so it waits for the pages to load.
import { nextTick, ref, type Ref } from 'vue'
import type { SpanBox } from './highlight'
import type { PDFPageProxy } from './pdf'
import { around } from './pdfScroll'
import { quoteOnPage } from './quote'
import type { PageBox } from './selection'

interface GroundParts {
  loaded: () => boolean
  proxies: Ref<ReadonlyMap<number, PDFPageProxy>>
  boxById: Ref<ReadonlyMap<string, { page: number; box: SpanBox }>>
  show: (passage: Map<number, PageBox[]>) => void
  clear: () => void
  reveal: (spanId: string) => Promise<void>
  revealBox: (page: number, box: PageBox) => Promise<void>
}

export function usePdfGround(parts: GroundParts) {
  /** The words were just painted; they draw the eye once. */
  const grounded = ref(false)
  const waiting: (() => void)[] = []
  let asked = 0

  /** Called once every page has loaded, or failed to. */
  function wake(): void {
    waiting.splice(0).forEach((done) => done())
  }

  /** False when the quoted words are not on the span's page: the span alone is shown. */
  async function ground(spanId: string, quote: string): Promise<boolean> {
    const ask = ++asked
    if (!parts.loaded()) await new Promise<void>((done) => waiting.push(done))
    const hit = parts.boxById.value.get(spanId)
    const proxy = hit ? parts.proxies.value.get(hit.page) : undefined
    const words = hit && proxy ? await quoteOnPage(proxy, quote, hit.box) : null
    if (ask !== asked) return !!words
    grounded.value = false
    if (!hit || !words) {
      parts.clear()
      await parts.reveal(spanId)
      return false
    }
    parts.show(new Map([[hit.page, words]]))
    await nextTick()
    grounded.value = true
    await parts.revealBox(hit.page, around(words))
    return true
  }

  return { ground, grounded, wake }
}
