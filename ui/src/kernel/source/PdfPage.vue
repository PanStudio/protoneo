<script setup lang="ts">
// One PDF page: a canvas rendered when the page scrolls into view, with span
// rectangles laid over it. Rects are in PDF points with a top-left origin.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { PageRect } from './highlight'
import type { PDFPageProxy } from './pdf'

const props = defineProps<{ page: PDFPageProxy; scale: number; rects: readonly PageRect[] }>()
const emit = defineEmits<{ 'span-click': [spanId: string] }>()

const root = ref<HTMLElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)
const viewport = props.page.getViewport({ scale: props.scale })
const size = ref({ width: viewport.width, height: viewport.height })
let rendered = -1
let observer: IntersectionObserver | null = null

// One render at a time per canvas: a newer scale cancels the one in flight.
let task: ReturnType<PDFPageProxy['render']> | null = null

async function render(): Promise<void> {
  if (!canvas.value || rendered === props.scale) return
  task?.cancel()
  rendered = props.scale
  const vp = props.page.getViewport({ scale: props.scale })
  const ratio = window.devicePixelRatio || 1
  size.value = { width: vp.width, height: vp.height }
  canvas.value.width = Math.floor(vp.width * ratio)
  canvas.value.height = Math.floor(vp.height * ratio)
  const current = props.page.render({
    canvas: canvas.value,
    viewport: vp,
    transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0],
  })
  task = current
  try {
    await current.promise
  } catch (cause) {
    // A cancelled render is expected when the scale changes mid-render.
    if ((cause as { name?: string }).name !== 'RenderingCancelledException') throw cause
  } finally {
    if (task === current) task = null
  }
}

onMounted(() => {
  observer = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting)) void render()
  }, { rootMargin: '400px' })
  if (root.value) observer.observe(root.value)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  task?.cancel()
})
watch(
  () => props.scale,
  () => {
    const vp = props.page.getViewport({ scale: props.scale })
    size.value = { width: vp.width, height: vp.height }
    rendered = -1
    void render()
  },
)
</script>

<template>
  <div ref="root" class="page" :style="{ width: `${size.width}px`, height: `${size.height}px` }" :data-page="page.pageNumber">
    <canvas ref="canvas" :style="{ width: `${size.width}px`, height: `${size.height}px` }" />
    <button
      v-for="r in rects"
      :key="r.spanId"
      type="button"
      class="rect"
      :class="{ focused: r.focused }"
      :data-span-id="r.spanId"
      :data-status="r.status ?? ''"
      :style="{ left: `${r.left * scale}px`, top: `${r.top * scale}px`, width: `${r.width * scale}px`, height: `${r.height * scale}px` }"
      :aria-label="`Span ${r.spanId}`"
      @click="emit('span-click', r.spanId)"
    />
  </div>
</template>

<style scoped>
.page {
  position: relative;
  background: white;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.15);
  margin: 0 auto;
}

canvas {
  display: block;
}

.rect {
  position: absolute;
  padding: 0;
  border: 1px solid color-mix(in srgb, var(--pn-accent) 60%, transparent);
  background: color-mix(in srgb, var(--pn-accent) 12%, transparent);
  border-radius: 2px;
  cursor: pointer;
  mix-blend-mode: multiply;
}

.rect[data-status='unverified'],
.rect[data-status='missing_span'] {
  border-color: var(--pn-danger);
  background: color-mix(in srgb, var(--pn-danger) 12%, transparent);
}

.rect.focused {
  border-width: 2px;
  background: color-mix(in srgb, #f2c200 35%, transparent);
}
</style>
