<script setup lang="ts">
// The PDF column of the source surface: pages with gutter marks, selection
// capture and scroll tracking. It reports what the reader does in page terms
// and leaves meaning to its owner.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useTextLayerSelection, textRects } from './textSelection'
import type { HeadingEntry, Span } from './adapters'
import { pageRects, spanBoxes, type Mark } from './highlight'
import type { PassageSelection, SpanMark } from './layers'
import { openPdf, type PDFDocumentProxy, type PDFPageProxy } from './pdf'
import PdfPage from './PdfPage.vue'
import GutterMarks from './GutterMarks.vue'
import { currentHeading } from './navigator'
import type { PdfZoom } from './pdfZoom'
import { placeMarks } from './placement'
import { passageFrom, type PageBox, type PageFrame } from './selection'

const props = defineProps<{
  fileUrl: string
  spans: readonly Span[]
  origin: 'top_left' | 'bottom_left'
  marks: readonly SpanMark[]
  outline: readonly HeadingEntry[]
  focusSpanId: string | null
  zoom: PdfZoom
  /** Narrow layout: full-width pages with marks over the margin. */
  compact: boolean
}>()
const emit = defineEmits<{
  passage: [selection: PassageSelection]
  'span-click': [spanId: string]
  'mark-click': [mark: SpanMark]
  section: [spanId: string | null]
}>()

const GUTTER = 60
const CELL = 20
const TOUCH_CELL = 40

const scroller = ref<HTMLElement | null>(null)
const stage = ref<HTMLElement | null>(null)
const pages = shallowRef<PDFPageProxy[]>([])
const failure = ref<string | null>(null)
const highlight = shallowRef<Map<number, PageBox[]>>(new Map())
const coarse = ref(false)
let doc: PDFDocumentProxy | null = null
let resize: ResizeObserver | null = null
let frame = 0
let pointerDown = false
let settle: ReturnType<typeof setTimeout> | null = null

useTextLayerSelection(stage)

const scale = computed(() => props.zoom.scale.value)
const heights = computed(() => new Map(pages.value.map((p) => [p.pageNumber, p.getViewport({ scale: 1 }).height])))
const widths = computed(() => new Map(pages.value.map((p) => [p.pageNumber, p.getViewport({ scale: 1 }).width])))
const boxes = computed(() => spanBoxes(props.spans, heights.value, props.origin))
const markBySpan = computed(() => {
  const map = new Map<string, Mark>()
  for (const m of props.marks) {
    if (!m.tint || map.get(m.spanId)?.tint) continue
    map.set(m.spanId, { spanId: m.spanId, anchorIds: [m.id], status: null, focused: false, tint: m.tint })
  }
  const focus = props.focusSpanId
  if (focus) map.set(focus, { spanId: focus, anchorIds: map.get(focus)?.anchorIds ?? [], status: null, focused: true })
  return map
})
const rects = computed(() => pageRects(props.spans, markBySpan.value, heights.value, props.origin))
const cell = computed(() => (props.compact || coarse.value ? TOUCH_CELL : CELL))

function rowsFor(page: number) {
  return placeMarks(props.marks, boxes.value.get(page) ?? [], widths.value.get(page) ?? 0, {
    scale: scale.value,
    rowHeight: cell.value,
    maxVisible: props.compact ? 1 : 3,
    stacked: props.compact,
  })
}
const rows = computed(() => new Map(pages.value.map((p) => [p.pageNumber, rowsFor(p.pageNumber)])))

function measure(): void {
  const first = pages.value[0]
  if (!first || !scroller.value || scroller.value.clientWidth === 0) return
  const room = scroller.value.clientWidth - (props.compact ? 0 : 2 * GUTTER + 8)
  props.zoom.measure(room, first.getViewport({ scale: 1 }).width)
}

async function open(url: string): Promise<void> {
  failure.value = null
  void doc?.destroy()
  pages.value = []
  try {
    doc = await openPdf(url)
    const loaded: PDFPageProxy[] = []
    for (let n = 1; n <= doc.numPages; n++) loaded.push(await doc.getPage(n))
    measure()
    pages.value = loaded
    measure()
    report()
    if (props.focusSpanId) void reveal(props.focusSpanId, 'center', 'auto')
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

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
  emit('passage', mapped.selection)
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

function report(): void {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    if (!scroller.value) return
    // Read just below the top edge, where a revealed heading lands.
    const box = scroller.value.getBoundingClientRect()
    const line = box.top + 40
    const here = frames().find((f) => f.bottom > line)
    if (here) emit('section', currentHeading(props.outline, boxes.value, here.page, Math.max(0, (line - here.top) / scale.value)))
  })
}

async function revealAt(page: number, y: number): Promise<void> {
  await nextTick()
  const el = stage.value?.querySelector<HTMLElement>(`[data-page="${page}"]`)
  if (!el || !scroller.value) return
  const delta = el.getBoundingClientRect().top - scroller.value.getBoundingClientRect().top
  scroller.value.scrollBy({ top: delta + y * scale.value - 16, behavior: smooth() })
}

function smooth(): ScrollBehavior {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
}

// Moves only this pane. scrollIntoView would also nudge any scrolling ancestor,
// which a parent placing the surface under its own chrome does not expect.
async function reveal(spanId: string, block: 'center' | 'start' = 'center', behavior = smooth()): Promise<void> {
  await nextTick()
  const el = stage.value?.querySelector(`[data-span-id="${CSS.escape(spanId)}"]`)
  if (!el || !scroller.value) return
  const r = el.getBoundingClientRect()
  const box = scroller.value.getBoundingClientRect()
  const start = block === 'start' || r.height > box.height
  const top = r.top - box.top - (start ? 16 : (box.height - r.height) / 2)
  const left = r.left < box.left || r.right > box.right ? r.left - box.left - GUTTER : 0
  scroller.value.scrollBy({ top, left, behavior })
}

function clearPassage(): void {
  highlight.value = new Map()
  document.getSelection()?.removeAllRanges()
}

defineExpose({ reveal, revealAt, clearPassage })

// A zoom keeps the reader at the same place in the document.
watch(scale, () => {
  const el = scroller.value
  if (!el || el.scrollTop === 0) return
  const at = el.scrollTop / el.scrollHeight
  void nextTick(() => {
    el.scrollTop = at * el.scrollHeight
  })
}, { flush: 'pre' })
watch(() => props.outline, report)
watch(() => props.compact, measure, { flush: 'post' })
watch(() => props.fileUrl, (url) => void open(url))

onMounted(() => {
  coarse.value = window.matchMedia?.('(pointer: coarse)').matches ?? false
  if (scroller.value && 'ResizeObserver' in window) {
    resize = new ResizeObserver(measure)
    resize.observe(scroller.value)
  }
  document.addEventListener('pointerup', onPointerUp)
  document.addEventListener('selectionchange', onSelectionChange)
  void open(props.fileUrl)
})
onBeforeUnmount(() => {
  resize?.disconnect()
  cancelAnimationFrame(frame)
  if (settle) clearTimeout(settle)
  document.removeEventListener('pointerup', onPointerUp)
  document.removeEventListener('selectionchange', onSelectionChange)
  void doc?.destroy()
})
</script>

<template>
  <div
    ref="scroller"
    class="pane"
    :class="{ compact, passage: highlight.size > 0 }"
    :style="{ '--pn-gutter': `${compact ? 0 : GUTTER}px`, '--pn-mark-cell': `${cell}px` }"
    @scroll.passive="report"
  >
    <p v-if="failure" class="note err" role="alert">Could not render the PDF: {{ failure }}</p>
    <p v-else-if="!pages.length" class="note">Rendering pages.</p>
    <div ref="stage" class="stage" @pointerdown="onPointerDown">
      <div v-for="page in pages" :key="page.pageNumber" class="sheet">
        <GutterMarks
          :class="{ overlay: compact }"
          side="left"
          :rows="(rows.get(page.pageNumber) ?? []).filter((r) => r.side === 'left')"
          @mark-click="emit('mark-click', $event)"
        />
        <PdfPage
          v-if="scroller"
          :page="page"
          :scale="scale"
          :rects="rects.get(page.pageNumber) ?? []"
          :boxes="boxes.get(page.pageNumber) ?? []"
          :highlight="highlight.get(page.pageNumber) ?? []"
          :scroll-root="scroller"
          :tabbable="false"
          @span-click="emit('span-click', $event)"
        />
        <GutterMarks
          :class="{ overlay: compact }"
          side="right"
          :rows="(rows.get(page.pageNumber) ?? []).filter((r) => r.side === 'right')"
          @mark-click="emit('mark-click', $event)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.pane {
  height: 100%;
  overflow: auto;
  scrollbar-gutter: stable;
  background: var(--pn-surface-muted);
}

.stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--pn-space-3);
  width: max-content;
  min-width: 100%;
  padding-block: var(--pn-space-3);
}

.compact .stage {
  padding-block: 0;
}

.sheet {
  position: relative;
  display: flex;
}

.note {
  padding: var(--pn-space-4);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
}

/* Once captured, the passage is painted by the page, so the browser's own
   selection tint would only double it. */
.passage :deep(.textLayer ::selection) {
  background: transparent;
}
</style>
