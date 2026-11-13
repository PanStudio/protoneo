<script setup lang="ts">
// The PDF column of the source surface: pages with gutter marks, an optional
// margin beside them, selection capture and scroll tracking. The first page
// paints before the rest load, and only the pages near the view mount; the
// others are blank sheets of the right size, so a long paper scrolls like a
// short one. Positions come from page sizes, never from reading the DOM while
// scrolling. It reports what the reader does in page terms and leaves meaning
// to its owner.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import type { HeadingEntry, Span } from './adapters'
import { pageRects, spanBoxes, type Mark, type SpanBox } from './highlight'
import type { PassageSelection, SpanMark } from './layers'
import { headingAt, headingTrack } from './navigator'
import { pageAt, pageTops, pageWindow, type PageSize } from './pageLayout'
import { openPdf, type PDFDocumentProxy, type PDFPageProxy } from './pdf'
import PdfPage from './PdfPage.vue'
import GutterMarks from './GutterMarks.vue'
import type { PdfZoom } from './pdfZoom'
import { placeMarks } from './placement'
import { usePdfSelection } from './pdfSelection'

export interface PdfPosition {
  page: number
  /** Points below the page's top. */
  offset: number
  /** How far through the document, 0 to 1. */
  fraction: number
  pages: number
}

const props = withDefaults(
  defineProps<{
    fileUrl: string
    spans: readonly Span[]
    origin: 'top_left' | 'bottom_left'
    marks: readonly SpanMark[]
    outline: readonly HeadingEntry[]
    focusSpanId: string | null
    zoom: PdfZoom
    /** Narrow layout: full-width pages with marks over the margin. */
    compact: boolean
    /** Width of a margin column beside the pages, filled by the `margin` slot; 0 for none. */
    margin?: number
  }>(),
  { margin: 0 },
)
const emit = defineEmits<{
  passage: [selection: PassageSelection]
  'span-click': [spanId: string]
  'mark-click': [mark: SpanMark]
  section: [spanId: string | null]
  position: [at: PdfPosition]
  painted: []
}>()

const GUTTER = 48
const GAP = 16
const PAD = 16
const MARGIN_GAP = 16
const CELL = 20
const TOUCH_CELL = 40
/** Pages mounted past the ones in view, on each side. */
const AHEAD = 1

const scroller = ref<HTMLElement | null>(null)
const stage = ref<HTMLElement | null>(null)
const sizes = shallowRef<PageSize[]>([])
const proxies = shallowRef<Map<number, PDFPageProxy>>(new Map())
const view = ref({ from: 1, to: 0 })
const failure = ref<string | null>(null)
const coarse = ref(false)
let doc: PDFDocumentProxy | null = null
let resize: ResizeObserver | null = null
let frame = 0
let viewHeight = 0
let painted = false
let section: string | null | undefined

const scale = computed(() => props.zoom.scale.value)
const pad = computed(() => (props.compact ? 0 : PAD))
const heights = computed(() => new Map(sizes.value.map((s, i) => [i + 1, s.height])))
const tops = computed(() => pageTops(sizes.value, scale.value, GAP))
const boxes = computed(() => spanBoxes(props.spans, heights.value, props.origin))
const boxById = computed(() => {
  const map = new Map<string, { page: number; box: SpanBox }>()
  for (const [page, list] of boxes.value) for (const box of list) map.set(box.spanId, { page, box })
  return map
})
const track = computed(() => headingTrack(props.outline, boxes.value))
const pinned = computed(() => (props.focusSpanId ? (boxById.value.get(props.focusSpanId)?.page ?? 0) : 0))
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
const { highlight, onPointerDown, clear: clearPassage } = usePdfSelection(stage, boxes, scale, (selection) => emit('passage', selection))
const rects = computed(() => pageRects(props.spans, markBySpan.value, heights.value, props.origin))
const cell = computed(() => (props.compact || coarse.value ? TOUCH_CELL : CELL))
const rows = computed(() => {
  const opts = { scale: scale.value, rowHeight: cell.value, maxVisible: props.compact ? 1 : 3, stacked: props.compact }
  return new Map(sizes.value.map((s, i) => [i + 1, placeMarks(props.marks, boxes.value.get(i + 1) ?? [], s.width, opts)]))
})

function mounted(page: number): PDFPageProxy | null {
  const proxy = proxies.value.get(page)
  if (!proxy) return null
  return (page >= view.value.from && page <= view.value.to) || page === pinned.value ? proxy : null
}

/** A span's top in CSS pixels from the first page's top, for whatever sits in the margin. */
function spanTop(spanId: string): number | null {
  const hit = boxById.value.get(spanId)
  return hit ? (tops.value[hit.page - 1] ?? 0) + hit.box.top * scale.value : null
}

function measure(): void {
  const first = sizes.value[0]
  const el = scroller.value
  if (!first || !el || el.clientWidth === 0) return
  viewHeight = el.clientHeight
  const room = el.clientWidth - (props.compact ? 0 : 2 * GUTTER + 8) - (props.margin ? props.margin + MARGIN_GAP : 0)
  props.zoom.measure(room, first.width)
}

function size(page: PDFPageProxy): PageSize {
  const vp = page.getViewport({ scale: 1 })
  return { width: vp.width, height: vp.height }
}

// Page one paints as soon as it loads. The other pages stand in at its size
// until their own sizes arrive, which for nearly every paper are the same.
async function open(url: string): Promise<void> {
  failure.value = null
  void doc?.destroy()
  sizes.value = []
  proxies.value = new Map()
  painted = false
  try {
    const opened = await openPdf(url)
    doc = opened
    performance.mark('pn:pdf-open')
    const first = await opened.getPage(1)
    if (doc !== opened) return
    sizes.value = Array.from({ length: opened.numPages }, () => size(first))
    proxies.value = new Map([[1, first]])
    measure()
    await nextTick()
    follow()
    const rest = await Promise.all(Array.from({ length: opened.numPages - 1 }, (_, i) => opened.getPage(i + 2)))
    if (doc !== opened) return
    const all = [first, ...rest]
    sizes.value = all.map(size)
    proxies.value = new Map(all.map((p) => [p.pageNumber, p]))
    await nextTick()
    follow()
    if (props.focusSpanId) void reveal(props.focusSpanId, 'center', 'auto')
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

function onPainted(): void {
  if (painted) return
  painted = true
  performance.mark('pn:first-page')
  emit('painted')
}

function onScroll(): void {
  if (frame) return
  frame = requestAnimationFrame(() => {
    frame = 0
    follow()
  })
}

/** Mounts the pages near the view and reports where the reader is. */
function follow(): void {
  const el = scroller.value
  if (!el || !sizes.value.length) return
  const y = el.scrollTop - pad.value
  const next = pageWindow(tops.value, y, y + viewHeight, AHEAD)
  if (next.from !== view.value.from || next.to !== view.value.to) view.value = next
  // The section is read just below the top edge, where a revealed heading lands.
  const line = y + 40
  const linePage = pageAt(tops.value, line)
  const lineOffset = Math.max(0, (line - (tops.value[linePage - 1] ?? 0)) / scale.value)
  const here = headingAt(track.value, props.outline[0]?.span_id ?? null, linePage, lineOffset)
  if (here !== section) emit('section', (section = here))
  const page = pageAt(tops.value, Math.max(0, y))
  const offset = Math.max(0, (y - (tops.value[page - 1] ?? 0)) / scale.value)
  const room = el.scrollHeight - el.clientHeight
  emit('position', { page, offset, fraction: room > 0 ? Math.min(1, el.scrollTop / room) : 1, pages: sizes.value.length })
}

function smooth(): ScrollBehavior {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
}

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

// Moves only this pane. scrollIntoView would also nudge any scrolling ancestor,
// which a parent placing the surface under its own chrome does not expect.
async function reveal(spanId: string, block: 'center' | 'start' = 'center', behavior = smooth()): Promise<void> {
  await nextTick()
  const hit = boxById.value.get(spanId)
  const el = hit ? sheet(hit.page) : null
  if (!hit || !el || !scroller.value) return
  const page = el.getBoundingClientRect()
  const box = scroller.value.getBoundingClientRect()
  const r = { top: page.top + hit.box.top * scale.value, height: hit.box.height * scale.value, left: page.left + GUTTER + hit.box.left * scale.value, width: hit.box.width * scale.value }
  const start = block === 'start' || r.height > box.height
  const top = r.top - box.top - (start ? 16 : (box.height - r.height) / 2)
  const left = r.left < box.left || r.left + r.width > box.right ? r.left - box.left - GUTTER : 0
  scroller.value.scrollBy({ top, left, behavior })
}

/** Scrolls by a share of the view, for keyboard paging. */
function page(direction: 1 | -1): void {
  scroller.value?.scrollBy({ top: direction * viewHeight * 0.9, behavior: smooth() })
}

defineExpose({ reveal, revealAt, clearPassage, page })

// A zoom keeps the reader at the same place in the document.
watch(scale, () => {
  const el = scroller.value
  if (!el || el.scrollTop === 0) return
  const at = el.scrollTop / el.scrollHeight
  void nextTick(() => {
    el.scrollTop = at * el.scrollHeight
    follow()
  })
}, { flush: 'pre' })
watch(() => props.outline, () => {
  section = undefined
  follow()
})
watch(() => [props.compact, props.margin], measure, { flush: 'post' })
watch(() => props.fileUrl, (url) => void open(url))

onMounted(() => {
  coarse.value = window.matchMedia?.('(pointer: coarse)').matches ?? false
  if (scroller.value && 'ResizeObserver' in window) {
    resize = new ResizeObserver(() => {
      measure()
      follow()
    })
    resize.observe(scroller.value)
  }
  void open(props.fileUrl)
})
onBeforeUnmount(() => {
  resize?.disconnect()
  cancelAnimationFrame(frame)
  void doc?.destroy()
  doc = null
})
</script>

<template>
  <div
    ref="scroller"
    class="pane"
    data-pdf-scroller
    :class="{ compact, passage: highlight.size > 0 }"
    :style="{ '--pn-gutter': `${compact ? 0 : GUTTER}px`, '--pn-mark-cell': `${cell}px` }"
    @scroll.passive="onScroll"
  >
    <p v-if="failure" class="note err" role="alert">Could not render the PDF: {{ failure }}</p>
    <p v-else-if="!sizes.length" class="note">Rendering pages.</p>
    <div ref="stage" class="stage" :style="{ paddingBlock: `${pad}px`, gap: `${MARGIN_GAP}px` }" @pointerdown="onPointerDown">
      <div class="sheets" :style="{ gap: `${GAP}px` }">
        <div v-for="(s, i) in sizes" :key="i" class="sheet" :data-sheet="i + 1">
          <GutterMarks
            :class="{ overlay: compact }"
            side="left"
            :rows="(rows.get(i + 1) ?? []).filter((r) => r.side === 'left')"
            @mark-click="emit('mark-click', $event)"
          />
          <PdfPage
            v-if="scroller && mounted(i + 1)"
            :page="mounted(i + 1)!"
            :scale="scale"
            :rects="rects.get(i + 1) ?? []"
            :boxes="boxes.get(i + 1) ?? []"
            :highlight="highlight.get(i + 1) ?? []"
            :scroll-root="scroller"
            :tabbable="false"
            @span-click="emit('span-click', $event)"
            @painted="onPainted"
          />
          <div v-else class="blank" :style="{ width: `${s.width * scale}px`, height: `${s.height * scale}px` }" aria-hidden="true" />
          <GutterMarks
            :class="{ overlay: compact }"
            side="right"
            :rows="(rows.get(i + 1) ?? []).filter((r) => r.side === 'right')"
            @mark-click="emit('mark-click', $event)"
          />
        </div>
      </div>
      <div v-if="margin && sizes.length" class="margin" :style="{ width: `${margin}px` }">
        <slot name="margin" :top="spanTop" :scale="scale" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.pane {
  position: relative;
  height: 100%;
  overflow: auto;
  scrollbar-gutter: stable;
  background: var(--pn-well);
}

.stage {
  display: flex;
  justify-content: center;
  align-items: flex-start;
  width: max-content;
  min-width: 100%;
}

.sheets {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.sheet {
  position: relative;
  display: flex;
}

.blank {
  flex: none;
  background: var(--pn-page-ground);
  outline: 1px solid var(--pn-border);
}

.margin {
  position: relative;
  flex: none;
  align-self: stretch;
}

.note {
  padding: var(--pn-space-4);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

/* The wait is said over the desk, so the pages do not jump up when it ends. */
.note:not(.err) {
  position: absolute;
  z-index: 1;
  inset-inline: 0;
  top: 0;
  text-align: center;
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
