// DOM side of text selection on pdf.js text layers. Without the end-of-content
// handling (taken from pdf.js TextLayerBuilder, which lives in its full viewer
// bundle) a drag across a gap between text runs makes the selection jump.
import { onBeforeUnmount, onMounted, type Ref } from 'vue'
import type { ClientBox } from './selection'

/** Boxes of the selected text runs, per text node so container boxes never leak in. */
export function textRects(range: Range, root: HTMLElement): ClientBox[] {
  const out: ClientBox[] = []
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!range.intersectsNode(node) || !node.parentElement?.closest('.textLayer')) continue
    const part = document.createRange()
    part.selectNodeContents(node)
    if (node === range.startContainer) part.setStart(node, range.startOffset)
    if (node === range.endContainer) part.setEnd(node, range.endOffset)
    for (const r of Array.from(part.getClientRects())) out.push({ left: r.left, top: r.top, right: r.right, bottom: r.bottom })
  }
  return out
}

function endOf(layer: Element): HTMLElement | null {
  return layer.querySelector<HTMLElement>(':scope .endOfContent')
}

function reset(layer: Element): void {
  const end = endOf(layer)
  if (end) {
    layer.append(end)
    end.style.width = ''
    end.style.height = ''
  }
  layer.classList.remove('selecting')
}

export function useTextLayerSelection(root: Ref<HTMLElement | null>): void {
  let down = false
  let prev: Range | null = null
  const layers = (): Element[] => Array.from(root.value?.querySelectorAll('.textLayer') ?? [])

  function onDown(event: Event): void {
    down = true
    const layer = (event.target as Element | null)?.closest?.('.textLayer')
    if (layer && root.value?.contains(layer)) layer.classList.add('selecting')
  }
  function onUp(): void {
    down = false
    layers().forEach(reset)
  }
  function onKeyUp(): void {
    if (!down) layers().forEach(reset)
  }
  function onChange(): void {
    const selection = document.getSelection()
    if (!selection || selection.rangeCount === 0) {
      layers().forEach(reset)
      return
    }
    const range = selection.getRangeAt(0)
    for (const layer of layers()) {
      if (range.intersectsNode(layer)) layer.classList.add('selecting')
      else reset(layer)
    }
    const modifyStart = prev !== null && (range.compareBoundaryPoints(Range.END_TO_END, prev) === 0 || range.compareBoundaryPoints(Range.START_TO_END, prev) === 0)
    prev = range.cloneRange()
    let anchor: Node | null = modifyStart ? range.startContainer : range.endContainer
    if (anchor.nodeType === Node.TEXT_NODE) anchor = anchor.parentNode
    if (!modifyStart && range.endOffset === 0) {
      do {
        while (anchor && !anchor.previousSibling) anchor = anchor.parentNode
        anchor = anchor?.previousSibling ?? null
      } while (anchor && !anchor.childNodes.length)
    }
    const layer = anchor?.parentElement?.closest('.textLayer')
    const end = layer && root.value?.contains(layer) ? endOf(layer) : null
    if (!anchor || !layer || !end) return
    end.style.width = (layer as HTMLElement).style.width
    end.style.height = (layer as HTMLElement).style.height
    end.style.userSelect = 'text'
    anchor.parentElement?.insertBefore(end, modifyStart ? anchor : anchor.nextSibling)
  }

  onMounted(() => {
    document.addEventListener('pointerdown', onDown)
    document.addEventListener('pointerup', onUp)
    document.addEventListener('keyup', onKeyUp)
    document.addEventListener('selectionchange', onChange)
    window.addEventListener('blur', onUp)
  })
  onBeforeUnmount(() => {
    document.removeEventListener('pointerdown', onDown)
    document.removeEventListener('pointerup', onUp)
    document.removeEventListener('keyup', onKeyUp)
    document.removeEventListener('selectionchange', onChange)
    window.removeEventListener('blur', onUp)
  })
}
