<script setup lang="ts">
// One side of a page's gutter. Each row sits at its span's height, and a row
// too crowded to show in full opens the rest from a +n button.
import { onBeforeUnmount, ref, watch } from 'vue'
import type { SpanMark } from './layers'
import MarkGlyph from './MarkGlyph.vue'
import type { GutterRow, GutterSide } from './placement'

defineProps<{ rows: readonly GutterRow[]; side: GutterSide }>()
const emit = defineEmits<{ 'mark-click': [mark: SpanMark] }>()
const open = ref<string | null>(null)
const root = ref<HTMLElement | null>(null)
let opener: HTMLElement | null = null

function pick(mark: SpanMark): void {
  open.value = null
  emit('mark-click', mark)
}

// The list is a disclosure: Esc closes it back onto its +n button, and a press
// anywhere else closes it where it stands.
function toggle(spanId: string, event: MouseEvent): void {
  opener = event.currentTarget as HTMLElement
  open.value = open.value === spanId ? null : spanId
}

function close(refocus: boolean): void {
  open.value = null
  if (refocus) opener?.focus()
}

function outside(event: PointerEvent): void {
  const target = event.target as Node | null
  if (target && (root.value?.querySelector('.list')?.contains(target) || opener?.contains(target))) return
  close(false)
}

watch(open, (value) => {
  if (value) document.addEventListener('pointerdown', outside, true)
  else document.removeEventListener('pointerdown', outside, true)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside, true))
</script>

<template>
  <div ref="root" class="gutter" :class="side" :data-gutter="side" @keydown.esc="open && close(true)">
    <div v-for="row in rows" :key="row.spanId" class="row" :style="{ top: `${row.top}px` }" :data-gutter-span="row.spanId">
      <button
        v-for="mark in row.visible"
        :key="mark.id"
        type="button"
        class="mark"
        :title="mark.label"
        :aria-label="mark.label"
        :data-mark-id="mark.id"
        @click="pick(mark)"
      >
        <span class="chip"><MarkGlyph :mark="mark" /></span>
      </button>
      <button
        v-if="row.overflow.length"
        type="button"
        class="mark more"
        :aria-label="`${row.overflow.length} more marks on this span`"
        :aria-expanded="open === row.spanId"
        @click="toggle(row.spanId, $event)"
      >
        <span class="chip">+{{ row.overflow.length }}</span>
      </button>
      <div v-if="open === row.spanId" class="list" role="group" :aria-label="`${row.overflow.length} more marks`">
        <button v-for="mark in row.overflow" :key="mark.id" type="button" class="item" :data-mark-id="mark.id" @click="pick(mark)">
          <MarkGlyph :mark="mark" />
          <span>{{ mark.label }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.gutter {
  position: relative;
  width: var(--pn-gutter);
  user-select: none;
}

.row {
  position: absolute;
  display: flex;
  gap: 0;
}

.left .row {
  right: 0;
  flex-direction: row-reverse;
}

.right .row {
  left: 0;
}

.mark {
  position: relative;
  display: grid;
  place-items: center;
  flex: none;
  width: var(--pn-mark-cell);
  height: var(--pn-mark-cell);
  padding: 0;
  border: 0;
  background: none;
  cursor: pointer;
}

.mark:hover .chip {
  background: var(--pn-surface-raised);
}

.chip {
  display: grid;
  place-items: center;
  min-width: 20px;
  height: 20px;
  border-radius: var(--pn-radius-sm);
}

.more {
  width: auto;
  min-width: var(--pn-mark-cell);
}

.more .chip {
  font: 500 var(--pn-text-xs) / 1 var(--pn-font-mono);
  color: var(--pn-text-muted);
}

.list {
  position: absolute;
  top: calc(100% + 4px);
  z-index: 20;
  width: 280px;
  max-width: 70vw;
  padding: 6px;
  background: var(--pn-surface-raised);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-shadow);
}

.left .list {
  left: 0;
}

.right .list {
  right: 0;
}

.item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  width: 100%;
  min-height: 40px;
  padding: 10px;
  border: 0;
  background: none;
  text-align: left;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) var(--pn-font);
  cursor: pointer;
}

.item {
  border-radius: var(--pn-radius);
}

.item:hover {
  background: var(--pn-surface-muted);
}

/* Narrow layouts have no room beside the page, so marks float over its margin
   on a chip of their own ground, stacked downward. The chip hugs the page edge
   and the target stays inside the margin, so neither covers the first or last
   letters of a line. */
.gutter.overlay .chip {
  min-width: 16px;
  height: 18px;
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
}

.overlay {
  position: absolute;
  top: 0;
  bottom: 0;
  z-index: 2;
  width: 24px;
  pointer-events: none;
}

.overlay .mark {
  width: 24px;
  min-width: 0;
}

.overlay.left .mark {
  place-items: center start;
  padding-left: 2px;
}

.overlay.right .mark {
  place-items: center end;
  padding-right: 2px;
}

.overlay.left {
  left: 0;
}

/* Over the page the gutter meets the screen's edge, so its list keeps a step in. */
.overlay.left .list {
  left: 4px;
}

.overlay.right .list {
  right: 4px;
}

.overlay.right {
  right: 0;
}

.overlay .row {
  flex-direction: column;
  pointer-events: auto;
}
</style>
