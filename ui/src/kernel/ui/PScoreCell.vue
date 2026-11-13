<script setup lang="ts">
// One score on a diverging scale: the cell color says where the value sits
// between the scale's ends, so splits across a row are visible at a glance. A
// boolean value sits at the ends: No at the low end, Yes at the high end.
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{ value: number | string | boolean | null | undefined; min?: number; max?: number; size?: 'sm' | 'md'; title?: string }>(),
  { min: 1, max: 5, size: 'md', title: undefined },
)

const bucket = computed(() => {
  if (typeof props.value === 'boolean') return props.value ? 5 : 1
  if (typeof props.value !== 'number' || props.max <= props.min) return 0
  const t = (props.value - props.min) / (props.max - props.min)
  return Math.min(5, Math.max(1, Math.round(t * 4) + 1))
})
const text = computed(() => {
  if (props.value === null || props.value === undefined) return '–'
  if (typeof props.value === 'boolean') return props.value ? 'Yes' : 'No'
  return typeof props.value === 'number' && !Number.isInteger(props.value) ? props.value.toFixed(1) : String(props.value)
})
</script>

<template>
  <span
    :class="['pn-score', `s-${bucket}`, size]"
    :title="title"
    :aria-label="title ? `${title}: ${text}` : text"
  >{{ text }}</span>
</template>

<style scoped>
.pn-score {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 40px;
  min-height: 32px;
  padding: 0 5px;
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface-muted);
  /* A held value without a stance colour still has to read on a card, in dark most of all. */
  box-shadow: inset 0 0 0 1px var(--pn-border);
  color: var(--pn-text-muted);
  flex: none;
}

.sm {
  min-width: 28px;
  min-height: 26px;
  padding: 0 4px;
  font-size: var(--pn-text-xs);
}

.s-1,
.s-2,
.s-3,
.s-4,
.s-5 {
  box-shadow: none;
}

.s-1 {
  background: var(--pn-stance-1);
  color: var(--pn-stance-ink-1);
}
.s-2 {
  background: var(--pn-stance-2);
  color: var(--pn-stance-ink-2);
}
.s-3 {
  background: var(--pn-stance-3);
  color: var(--pn-stance-ink-3);
}
.s-4 {
  background: var(--pn-stance-4);
  color: var(--pn-stance-ink-4);
}
.s-5 {
  background: var(--pn-stance-5);
  color: var(--pn-stance-ink-5);
}
</style>
