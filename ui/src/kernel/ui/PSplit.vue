<script setup lang="ts">
// Two panes side by side with a draggable divider; stacks below 960 px. The
// right pane width is remembered per `storageKey`.
import { onBeforeUnmount, ref } from 'vue'

const props = withDefaults(defineProps<{ initial?: number; min?: number; max?: number; storageKey?: string }>(), {
  initial: 540,
  min: 320,
  max: 900,
  storageKey: undefined,
})

function stored(): number {
  if (!props.storageKey) return props.initial
  try {
    const v = Number(window.localStorage.getItem(`protoneo.split.${props.storageKey}`))
    return Number.isFinite(v) && v >= props.min && v <= props.max ? v : props.initial
  } catch {
    return props.initial
  }
}

const width = ref(stored())
let startX = 0
let startW = 0

function onMove(e: PointerEvent): void {
  width.value = Math.min(props.max, Math.max(props.min, startW + (startX - e.clientX)))
}

function onUp(): void {
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
  if (!props.storageKey) return
  try {
    window.localStorage.setItem(`protoneo.split.${props.storageKey}`, String(width.value))
  } catch {
    // Remembering the width is a convenience only.
  }
}

function onDown(e: PointerEvent): void {
  startX = e.clientX
  startW = width.value
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

function onKey(e: KeyboardEvent): void {
  if (e.key === 'ArrowLeft') width.value = Math.min(props.max, width.value + 24)
  if (e.key === 'ArrowRight') width.value = Math.max(props.min, width.value - 24)
}

onBeforeUnmount(onUp)
</script>

<template>
  <div class="pn-split" :style="{ '--pn-split-right': `${width}px` }">
    <div class="pane left"><slot name="left" /></div>
    <div
      class="handle"
      role="separator"
      aria-orientation="vertical"
      tabindex="0"
      aria-label="Resize panes"
      @pointerdown.prevent="onDown"
      @keydown="onKey"
    />
    <div class="pane right"><slot name="right" /></div>
  </div>
</template>

<style scoped>
.pn-split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 1px var(--pn-split-right);
  min-height: 0;
  height: 100%;
}

.pane {
  min-width: 0;
  min-height: 0;
  overflow: auto;
}

.handle {
  position: relative;
  background: var(--pn-border);
  cursor: col-resize;
}

.handle::after {
  content: '';
  position: absolute;
  inset: 0 -4px;
}

.handle:hover,
.handle:focus-visible {
  background: var(--pn-text);
}

@media (max-width: 960px) {
  .pn-split {
    grid-template-columns: minmax(0, 1fr);
    height: auto;
  }

  .handle {
    display: none;
  }

  .pane {
    overflow: visible;
  }

  .right {
    border-top: 1px solid var(--pn-border);
  }
}
</style>
