<script lang="ts">
/**
 * A document's pages as cells: one a page, or, past `max`, neighbouring pages
 * folded into one cell so the strip keeps its width. A cell is on when any of
 * its pages was read.
 */
export function stripCells(pages: number, read: ReadonlySet<number>, max = 32): boolean[] {
  if (!(pages > 0)) return []
  const size = Math.ceil(pages / Math.max(1, max))
  const out: boolean[] = []
  for (let first = 1; first <= pages; first += size) {
    let on = false
    for (let p = first; p < first + size && p <= pages; p++) if (read.has(p)) on = true
    out.push(on)
  }
  return out
}
</script>

<script setup lang="ts">
// Where the reader stands with a source (spec 09, paper): its pages side by
// side, the ones read filled in graphite. Unread pages are a faint wash, never
// an outline: a row of outlined boxes reads as missing glyphs. The label says
// it in words.
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    pages: number
    /** Page numbers read, from 1. */
    read: ReadonlySet<number> | readonly number[]
    /** What the strip says to a screen reader: "3 of 12 pages read". */
    label: string
    max?: number
  }>(),
  { max: 32 },
)

const cells = computed(() => stripCells(props.pages, props.read instanceof Set ? props.read : new Set(props.read), props.max))
</script>

<template>
  <span v-if="cells.length" class="pn-page-strip" role="img" :aria-label="label">
    <span v-for="(on, i) in cells" :key="i" :class="['cell', { on }]" />
  </span>
</template>

<style scoped>
.pn-page-strip {
  display: flex;
  gap: 2px;
  max-width: 100%;
}

.cell {
  flex: 0 1 7px;
  min-width: 2px;
  height: 12px;
  border-radius: 1px;
  background: color-mix(in oklab, var(--pn-graphite) 22%, transparent);
}

.cell.on {
  background: var(--pn-graphite);
}
</style>
