// The reader's place in a document: where the page is, and where they left
// off. The first position reported means the pages are laid out, so the saved
// place is restored then; later positions are saved after the scroll settles.
// Pages the reader stays on count toward their reading progress.
import { onScopeDispose, shallowRef, type Ref } from 'vue'
import type { PdfPosition } from '../source/PdfPane.vue'
import { pageDwell } from './progress'
import { loadPlace, savePlace } from './room'

export function useReadingPlace(
  sourceId: () => string,
  /** A link to a span decides where the room opens, over the saved place. */
  focused: () => boolean,
  revealAt: (page: number, offset: number) => void,
): { position: Ref<PdfPosition | null>; follow(at: PdfPosition): void; reset(): void } {
  const position = shallowRef<PdfPosition | null>(null)
  let placed = false
  let saving = 0
  const dwell = pageDwell(sourceId)
  onScopeDispose(dwell.stop)

  function follow(at: PdfPosition): void {
    position.value = at
    if (!placed) {
      placed = true
      const saved = focused() ? null : loadPlace(sourceId())
      if (saved && saved.page <= at.pages && (saved.page > 1 || saved.offset > 0)) revealAt(saved.page, saved.offset)
      else dwell.at(at)
      return
    }
    dwell.at(at)
    clearTimeout(saving)
    const id = sourceId()
    saving = window.setTimeout(() => savePlace(id, { page: at.page, offset: at.offset }), 600)
  }

  function reset(): void {
    clearTimeout(saving)
    dwell.stop()
    placed = false
    position.value = null
  }

  return { position, follow, reset }
}
