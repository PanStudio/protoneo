<script setup lang="ts">
// Draws a line from an element on the left of a container to the element
// matching `toSelector` on the right, and keeps it attached while either
// side scrolls. Used to tie a citation to its highlighted span.
import { onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps<{ container: HTMLElement | null; from: HTMLElement | null; toSelector: string | null }>()

const path = ref<string | null>(null)
const ends = ref<[number, number, number, number] | null>(null)
let frame = 0

function measure(): void {
  frame = 0
  const c = props.container
  const to = c && props.toSelector ? c.querySelector<HTMLElement>(props.toSelector) : null
  if (!c || !props.from || !to || !props.from.isConnected) {
    path.value = null
    return
  }
  const box = c.getBoundingClientRect()
  const a = props.from.getBoundingClientRect()
  const b = to.getBoundingClientRect()
  const visible = (r: DOMRect) => r.bottom > box.top && r.top < box.bottom && r.width > 0
  if (!visible(a) || !visible(b)) {
    path.value = null
    return
  }
  const x1 = a.right - box.left
  const y1 = a.top + Math.min(a.height / 2, 12) - box.top
  const x2 = b.left - box.left
  const y2 = b.top + Math.min(b.height / 2, 10) - box.top
  const mid = Math.max(x1 + 16, (x1 + x2) / 2)
  path.value = `M${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`
  ends.value = [x1, y1, x2, y2]
}

function schedule(): void {
  if (!frame) frame = requestAnimationFrame(measure)
}

function listen(c: HTMLElement | null, on: boolean): void {
  if (!c) return
  const method = on ? 'addEventListener' : 'removeEventListener'
  c[method]('scroll', schedule, true)
  window[method]('resize', schedule)
}

watch(
  () => [props.container, props.from, props.toSelector] as const,
  ([c], old) => {
    listen(old?.[0] ?? null, false)
    listen(c, true)
    // The target may render a moment later (PDF pages, smooth scroll).
    for (const ms of [0, 120, 400, 900]) setTimeout(schedule, ms)
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  listen(props.container, false)
  if (frame) cancelAnimationFrame(frame)
})
</script>

<template>
  <svg v-if="path && ends" class="pn-connector" aria-hidden="true">
    <path :d="path" class="line" />
    <circle :cx="ends[0]" :cy="ends[1]" r="3" />
    <circle :cx="ends[2]" :cy="ends[3]" r="3" />
  </svg>
</template>

<style scoped>
.pn-connector {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 5;
  overflow: hidden;
}

.line {
  fill: none;
  stroke: var(--pn-signal);
  stroke-width: 1.5;
  stroke-dasharray: 400;
  stroke-dashoffset: 400;
  animation: draw 160ms var(--pn-ease) forwards;
}

circle {
  fill: var(--pn-signal);
}

@keyframes draw {
  to {
    stroke-dashoffset: 0;
  }
}
</style>
