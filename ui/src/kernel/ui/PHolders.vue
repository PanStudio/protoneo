<script setup lang="ts">
// Who holds the work, as one strip (spec 09, Home): ink is yours, hatched
// pencil the machines' (it marches while they work), graphite what is done,
// danger what stopped. Each holder's share is its count; the legend counts
// every holder, a zero greyed so the reader sees it is none and not missing.
import { computed } from 'vue'

export type HolderTone = 'yours' | 'work' | 'done' | 'stopped'

export interface Holder {
  id: string
  /** Lower case, read after the count: "waiting on you", "with the panel". */
  label: string
  n: number
  tone: HolderTone
}

const props = withDefaults(defineProps<{ groups: readonly Holder[]; legend?: boolean }>(), { legend: true })

const held = computed(() => props.groups.filter((g) => g.n > 0))
const said = computed(() => held.value.map((g) => `${g.n} ${g.label}`).join(', ') || 'Nothing yet')
</script>

<template>
  <div class="pn-holders">
    <div :class="['hold', { empty: !held.length }]" role="img" :aria-label="said">
      <span v-for="g in held" :key="g.id" :class="['seg', g.tone]" :style="{ flexGrow: g.n }" />
    </div>
    <ul v-if="legend" class="legend">
      <li v-for="g in groups" :key="g.id" :class="[g.tone, { none: !g.n }]"><span class="key" aria-hidden="true" /><b class="pn-num">{{ g.n }}</b> {{ g.label }}</li>
    </ul>
  </div>
</template>

<style scoped>
.pn-holders {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

/* A stroke, not a slab: who holds the work is drawn as one ruled line. */
.hold {
  display: flex;
  gap: 3px;
  height: 8px;
}

.hold.empty {
  border-radius: 2px;
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
}

.seg {
  flex-basis: 0;
  min-width: 8px;
  border-radius: 2px;
}

.legend > .yours > .key,
.seg.yours {
  background: var(--pn-ink);
}

.legend > .work > .key,
.seg.work {
  background: var(--pn-hatch);
  background-size: 10px 10px;
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.seg.work {
  animation: pn-march var(--pn-dur-march) linear infinite;
}

.legend > .done > .key,
.seg.done {
  background: var(--pn-graphite);
}

.legend > .stopped > .key,
.seg.stopped {
  background: var(--pn-danger);
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-5);
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.legend li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.legend b {
  color: var(--pn-text);
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.legend > .yours > b {
  color: var(--pn-ink);
}

.key {
  width: 10px;
  height: 10px;
  border-radius: 2px;
}

.legend > .none,
.legend > .none > b {
  color: var(--pn-text-faint);
  font-weight: 500;
}

.legend > .none > .key {
  background: none;
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
}

@media (prefers-reduced-motion: reduce) {
  .seg.work {
    animation: none;
  }
}
</style>
