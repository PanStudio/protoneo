<script setup lang="ts">
// One PDF page: a canvas and a selectable text layer, both rendered when the
// page nears the view, with span boxes painted over them. Boxes never take the
// pointer, so text selects underneath them; clicks find their span by hit test
// and keyboard users still reach the boxes. Rects are in points, top-left origin.
import type { TextLayer } from 'pdfjs-dist'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { PageRect, SpanBox } from './highlight'
import type { PDFPageProxy } from './pdf'
import { spanAtPoint, type PageBox } from './selection'

const props = withDefaults(
  defineProps<{
    page: PDFPageProxy
    scale: number
    rects: readonly PageRect[]
    /** Every span on this page, for hit-testing a click. */
    boxes?: readonly SpanBox[]
    /** The current passage, painted until it changes. */
    highlight?: readonly PageBox[]
    /** The scrolling ancestor; render distance is measured against it. */
    scrollRoot?: HTMLElement | null
    /** False when something else, such as gutter marks, is the keyboard path to a span. */
    tabbable?: boolean
  }>(),
  { boxes: () => [], highlight: () => [], scrollRoot: null, tabbable: true },
)
const emit = defineEmits<{ 'span-click': [spanId: string] }>()

const root = ref<HTMLElement | null>(null)
const host = ref<HTMLElement | null>(null)
const textHost = ref<HTMLElement | null>(null)
const natural = props.page.getViewport({ scale: 1 })
const size = computed(() => ({ width: natural.width * props.scale, height: natural.height * props.scale }))

let visible = false
let rendered = -1
let observer: IntersectionObserver | null = null
let task: ReturnType<PDFPageProxy['render']> | null = null
let textLayer: TextLayer | null = null
let settle: ReturnType<typeof setTimeout> | null = null

// Each render draws to a fresh canvas and swaps it in when done, so a zoom or a
// pane resize stretches the old bitmap for a moment instead of flashing white.
async function renderCanvas(): Promise<void> {
  if (!host.value || rendered === props.scale) return
  task?.cancel()
  rendered = props.scale
  const vp = props.page.getViewport({ scale: props.scale })
  const ratio = window.devicePixelRatio || 1
  const fresh = document.createElement('canvas')
  fresh.width = Math.floor(vp.width * ratio)
  fresh.height = Math.floor(vp.height * ratio)
  const current = props.page.render({ canvas: fresh, viewport: vp, transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0] })
  task = current
  try {
    await current.promise
    host.value?.replaceChildren(fresh)
  } catch (cause) {
    // A cancelled render is expected when the scale changes mid-render.
    if ((cause as { name?: string }).name !== 'RenderingCancelledException') throw cause
  } finally {
    if (task === current) task = null
  }
}

// The layer sizes itself from --total-scale-factor, so a zoom needs no new layer.
async function renderText(): Promise<void> {
  if (textLayer || !textHost.value) return
  const { TextLayer: Layer } = await import('pdfjs-dist')
  if (textLayer || !textHost.value) return
  const layer = new Layer({
    textContentSource: props.page.streamTextContent({ includeMarkedContent: true, disableNormalization: true }),
    container: textHost.value,
    viewport: props.page.getViewport({ scale: props.scale }),
  })
  textLayer = layer
  await layer.render()
  const end = document.createElement('div')
  end.className = 'endOfContent'
  textHost.value?.append(end)
}

function release(): void {
  task?.cancel()
  rendered = -1
  host.value?.replaceChildren()
}

function onClick(event: MouseEvent): void {
  if (!root.value || document.getSelection()?.isCollapsed === false) return
  const r = root.value.getBoundingClientRect()
  const span = spanAtPoint(props.boxes, (event.clientX - r.left) / props.scale, (event.clientY - r.top) / props.scale)
  if (span) emit('span-click', span.spanId)
}

onMounted(() => {
  observer = new IntersectionObserver(
    (entries) => {
      visible = entries.some((e) => e.isIntersecting)
      if (visible) {
        void renderCanvas()
        void renderText()
      } else if (props.scrollRoot) {
        // Without a known scroller the margin cannot apply, and releasing would
        // blank a page the moment it left the view.
        release()
      }
    },
    { root: props.scrollRoot, rootMargin: '800px' },
  )
  if (root.value) observer.observe(root.value)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  task?.cancel()
  textLayer?.cancel()
  if (settle) clearTimeout(settle)
})
watch(
  () => props.scale,
  () => {
    if (settle) clearTimeout(settle)
    settle = setTimeout(() => {
      if (visible) void renderCanvas()
    }, 120)
  },
)
</script>

<template>
  <div
    ref="root"
    class="page pn-pdf-island"
    :style="{ width: `${size.width}px`, height: `${size.height}px`, '--total-scale-factor': scale }"
    :data-page="page.pageNumber"
    @click="onClick"
  >
    <div ref="host" class="canvas" />
    <div
      v-for="(h, i) in highlight"
      :key="i"
      class="passage"
      :style="{ left: `${h.left * scale}px`, top: `${h.top * scale}px`, width: `${h.width * scale}px`, height: `${h.height * scale}px` }"
    />
    <div ref="textHost" class="textLayer" />
    <button
      v-for="r in rects"
      :key="r.spanId"
      type="button"
      class="rect"
      :class="{ focused: r.focused }"
      :tabindex="tabbable ? 0 : -1"
      :data-span-id="r.spanId"
      :data-status="r.status ?? ''"
      :data-tint="r.tint"
      :style="{ left: `${r.left * scale}px`, top: `${r.top * scale}px`, width: `${r.width * scale}px`, height: `${r.height * scale}px` }"
      :aria-label="`Span ${r.spanId}`"
      @click.stop="emit('span-click', r.spanId)"
    />
  </div>
</template>

<style scoped>
/* pdf.js appends a measuring canvas to <body> and expects its viewer CSS to hide it. */
:global(.hiddenCanvasElement) {
  display: none;
}

.page {
  position: relative;
  flex: none;
  background: var(--pn-page-ground);
  outline: 1px solid var(--pn-border);
  --scale-round-x: 1px;
  --scale-round-y: 1px;
}

.canvas,
.canvas :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
}

.canvas {
  position: absolute;
  inset: 0;
}

.passage {
  position: absolute;
  background: var(--pn-hl);
  mix-blend-mode: multiply;
  pointer-events: none;
}

.rect {
  position: absolute;
  padding: 0;
  border: 1px solid color-mix(in srgb, var(--pn-accent) 60%, transparent);
  background: color-mix(in srgb, var(--pn-accent) 12%, transparent);
  mix-blend-mode: multiply;
  pointer-events: none;
}

.rect[data-tint] {
  border-color: transparent;
}

.rect[data-tint='accent'] {
  background: var(--pn-accent-soft);
}

.rect[data-tint='signal'] {
  background: var(--pn-signal-soft);
}

.rect[data-tint='warn'] {
  background: var(--pn-warn-soft);
}

.rect[data-tint='danger'] {
  background: var(--pn-danger-soft);
}

.rect[data-status='unverified'],
.rect[data-status='missing_span'] {
  border-color: var(--pn-danger);
  background: var(--pn-danger-soft);
}

.rect.focused {
  border: 2px solid var(--pn-accent);
  background: var(--pn-hl-on);
}

.textLayer {
  position: absolute;
  inset: 0;
  overflow: clip;
  line-height: 1;
  text-align: initial;
  text-size-adjust: none;
  forced-color-adjust: none;
  transform-origin: 0 0;
  caret-color: CanvasText;
  --min-font-size: 1;
  --text-scale-factor: calc(var(--total-scale-factor) * var(--min-font-size));
  --min-font-size-inv: calc(1 / var(--min-font-size));
}

.textLayer :deep(span),
.textLayer :deep(br) {
  color: transparent;
  position: absolute;
  white-space: pre;
  cursor: text;
  transform-origin: 0% 0%;
}

.textLayer :deep(> :not(.markedContent)),
.textLayer :deep(.markedContent span:not(.markedContent)) {
  z-index: 1;
  --font-height: 0;
  font-size: calc(var(--text-scale-factor) * var(--font-height));
  --scale-x: 1;
  --rotate: 0deg;
  transform: rotate(var(--rotate)) scaleX(var(--scale-x)) scale(var(--min-font-size-inv));
}

.textLayer :deep(.markedContent) {
  display: contents;
}

.textLayer :deep(span[role='img']) {
  user-select: none;
  cursor: default;
}

/* Text is drawn by the canvas below, so the selection tints rather than covers it. */
.textLayer :deep(::selection) {
  background: color-mix(in srgb, var(--pn-hl-on) 55%, transparent);
}

.textLayer :deep(br::selection) {
  background: transparent;
}

.textLayer :deep(.endOfContent) {
  display: block;
  position: absolute;
  inset: 100% 0 0;
  z-index: 0;
  cursor: default;
  user-select: none;
}

.textLayer.selecting :deep(.endOfContent) {
  top: 0;
}
</style>
