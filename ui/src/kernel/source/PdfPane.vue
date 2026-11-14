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
import { headingAt, headingTrack, spansInView } from './navigator'
import { pageAt, pageTops, pageWindow, type PageSize } from './pageLayout'
import { closePdf, openPdf, pdfFailure, type PDFDocumentProxy, type PDFPageProxy } from './pdf'
import PdfPage from './PdfPage.vue'
import GutterMarks from './GutterMarks.vue'
import { smooth, usePdfScroll, useZoomPlace } from './pdfScroll'
import type { PdfZoom } from './pdfZoom'
import { gutterFit, placeMarks } from './placement'
import { usePdfGround } from './pdfGround'
import { usePdfSelection } from './pdfSelection'
import WaitingSheet from './WaitingSheet.vue'
import PEmpty from '../ui/PEmpty.vue'

export interface PdfPosition {
  page: number
  /** Points below the page's top. */
  offset: number
  /** How far through the document, 0 to 1. */
  fraction: number
  pages: number
  /** The spans on screen, for counting what the reader has in view. */
  seen?: readonly string[]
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
const { highlight, onPointerDown, clear: clearPassage, show: showPassage } = usePdfSelection(stage, boxes, scale, (selection) => emit('passage', selection))
const rects = computed(() => pageRects(props.spans, markBySpan.value, heights.value, props.origin))
const cell = computed(() => (props.compact || coarse.value ? TOUCH_CELL : CELL))
const rows = computed(() => {
  const opts = { scale: scale.value, rowHeight: cell.value, ...gutterFit(GUTTER, cell.value, props.compact) }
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
  if (doc) closePdf(doc)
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
    failure.value = pdfFailure(cause)
  }
  wake()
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
  const endPage = pageAt(tops.value, Math.max(0, y + viewHeight))
  const end = { page: endPage, y: Math.max(0, (y + viewHeight - (tops.value[endPage - 1] ?? 0)) / scale.value) }
  const seen = spansInView(boxes.value, { page, y: offset }, end)
  emit('position', { page, offset, fraction: room > 0 ? Math.min(1, el.scrollTop / room) : 1, pages: sizes.value.length, seen })
}

const { revealAt, revealBox } = usePdfScroll(scroller, stage, scale, GUTTER)

function reveal(spanId: string, block: 'center' | 'start' = 'center', behavior = smooth()): Promise<void> {
  const hit = boxById.value.get(spanId)
  return hit ? revealBox(hit.page, hit.box, block, behavior) : Promise.resolve()
}

const loaded = () => sizes.value.length > 0 && proxies.value.size === sizes.value.length
const { ground, grounded, wake } = usePdfGround({ loaded, proxies, boxById, show: showPassage, clear: clearPassage, reveal, revealBox })

/** Scrolls by a share of the view, for keyboard paging. */
function page(direction: 1 | -1): void {
  scroller.value?.scrollBy({ top: direction * viewHeight * 0.9, behavior: smooth() })
}

defineExpose({ reveal, revealAt, clearPassage, page, ground })

const onWheel = useZoomPlace(scroller, scale, () => props.zoom, follow)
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
  if (doc) closePdf(doc)
  doc = null
})
</script>

<template>
  <div
    ref="scroller"
    class="pane"
    data-pdf-scroller
    :class="{ compact, passage: highlight.size > 0, grounded }"
    :style="{ '--pn-gutter': `${compact ? 0 : GUTTER}px`, '--pn-mark-cell': `${cell}px` }"
    @scroll.passive="onScroll"
    @wheel="onWheel"
  >
    <PEmpty v-if="failure" class="failed" title="The PDF did not open" tone="bad" :retry="() => open(fileUrl)">
      {{ failure }} Everything else here still works.
    </PEmpty>
    <WaitingSheet v-else-if="!sizes.length" label="Rendering the pages" :compact="compact" in-pane />
    <div ref="stage" class="stage" :style="{ paddingBlock: `${pad}px`, gap: `${MARGIN_GAP}px` }" @pointerdown="(e) => ((grounded = false), onPointerDown(e))">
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

.failed {
  margin: var(--pn-space-5) auto;
  max-width: 60ch;
}

/* Once captured, the passage is painted by the page, so the browser's own
   selection tint would only double it. */
.passage :deep(.textLayer ::selection) {
  background: transparent;
}

/* A citation's words, found: the words carry the tint, the span keeps only its
   outline, and the words draw the eye once as they land. */
.grounded :deep(.rect.focused) {
  border-width: 1px;
  background: none;
}

.grounded :deep(.passage) {
  animation: land 1.1s var(--pn-ease-out) both;
}

@keyframes land {
  from {
    box-shadow: 0 0 0 7px color-mix(in srgb, var(--pn-accent) 40%, transparent);
  }
  to {
    box-shadow: 0 0 0 0 transparent;
  }
}

@media (prefers-reduced-motion: reduce) {
  .grounded :deep(.passage) {
    animation: none;
  }
}
</style>
