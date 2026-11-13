// Selection on PDF pages: reads what the reader selects on the text layers into
// a passage, and keeps the captured passage painted after the browser's own
// selection is gone.
import { onBeforeUnmount, onMounted, shallowRef, type Ref } from 'vue'
import type { SpanBox } from './highlight'
import type { PassageSelection } from './layers'
import { passageFrom, type PageBox, type PageFrame } from './selection'
import { textRects, useTextLayerSelection } from './textSelection'

export function usePdfSelection(
  stage: Ref<HTMLElement | null>,
  boxes: Ref<ReadonlyMap<number, readonly SpanBox[]>>,
  scale: Ref<number>,
  onPassage: (selection: PassageSelection) => void,
) {
  const highlight = shallowRef<Map<number, PageBox[]>>(new Map())
  let pointerDown = false
  let settle: ReturnType<typeof setTimeout> | null = null

  useTextLayerSelection(stage)

  function frames(): PageFrame[] {
    const list = stage.value?.querySelectorAll<HTMLElement>('[data-page]') ?? []
    return Array.from(list, (el) => {
      const r = el.getBoundingClientRect()
      return { page: Number(el.dataset.page), left: r.left, top: r.top, right: r.right, bottom: r.bottom, scale: scale.value }
    })
  }

  /** Reads the browser selection into a passage. A selection elsewhere on the screen is none of ours. */
  function capture(): void {
    const selection = document.getSelection()
    if (!selection || selection.isCollapsed || !stage.value) return
    const range = selection.getRangeAt(0)
    if (!stage.value.contains(range.commonAncestorContainer)) return
    const mapped = passageFrom(selection.toString(), textRects(range, stage.value), frames(), boxes.value)
    if (!mapped.selection.quote) return
    highlight.value = mapped.highlight
    onPassage(mapped.selection)
  }

  // A press on the page starts over. Left selected, the text would turn the next
  // drag into a drag-and-drop of itself rather than a new selection.
  function onPointerDown(event: PointerEvent): void {
    if (!(event.target as Element).closest('[data-page]')) return
    pointerDown = true
    highlight.value = new Map()
    if (event.button === 0 && !event.shiftKey) document.getSelection()?.removeAllRanges()
  }

  function onPointerUp(): void {
    if (!pointerDown) return
    pointerDown = false
    capture()
  }

  // Keyboard and touch selections end without a pointerup on the text.
  function onSelectionChange(): void {
    if (pointerDown) return
    if (settle) clearTimeout(settle)
    settle = setTimeout(capture, 200)
  }

  function clear(): void {
    highlight.value = new Map()
    document.getSelection()?.removeAllRanges()
  }

  /** Paints a passage found some other way, such as the words a citation quotes. */
  function show(next: Map<number, PageBox[]>): void {
    document.getSelection()?.removeAllRanges()
    highlight.value = next
  }

  onMounted(() => {
    document.addEventListener('pointerup', onPointerUp)
    document.addEventListener('selectionchange', onSelectionChange)
  })
  onBeforeUnmount(() => {
    if (settle) clearTimeout(settle)
    document.removeEventListener('pointerup', onPointerUp)
    document.removeEventListener('selectionchange', onSelectionChange)
  })

  return { highlight, onPointerDown, clear, show }
}
