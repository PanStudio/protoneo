<script setup lang="ts">
// A machine at work (spec 09, the exchange): what it is doing, for how long and
// how far along, in pencil. It is a status, not an event: polite to screen
// readers, quiet on the page, and it never asks for a click. Stopped says why.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { formatDuration } from './status'

export type WorkingState = 'working' | 'queued' | 'stopped' | 'done'

const props = withDefaults(
  defineProps<{
    /** What it is doing, as a sentence: "Three seats are reading". */
    label: string
    state?: WorkingState
    /** The current phase in a word or two: "Checking quotes". */
    phase?: string | null
    /** ISO time it started; shows the time spent. */
    since?: string | null
    done?: number | null
    total?: number | null
    /** One line, for bars and list rows. */
    inline?: boolean
  }>(),
  { state: 'working', phase: null, since: null, done: null, total: null },
)

const now = ref(Date.now())
let tick: ReturnType<typeof setInterval> | null = null
watch(
  () => props.state === 'working' && !!props.since,
  (on) => {
    if (tick) clearInterval(tick)
    tick = on ? setInterval(() => (now.value = Date.now()), 1000) : null
  },
  { immediate: true },
)
onBeforeUnmount(() => tick && clearInterval(tick))

const elapsed = computed(() => {
  if (!props.since) return null
  const s = (now.value - Date.parse(props.since)) / 1000
  return Number.isFinite(s) && s > 0 ? formatDuration(s) : null
})
const counted = computed(() => props.total !== null && props.total > 0 && props.done !== null)
const pct = computed(() => (counted.value ? Math.min(100, Math.round((props.done! / props.total!) * 100)) : 0))
</script>

<template>
  <div :class="['pn-working', `is-${state}`, { inline }]">
    <span class="nib" aria-hidden="true" />
    <!-- Only the words are live: the clock ticks every second and would be read out each time. -->
    <span class="what" role="status" aria-live="polite">
      <span class="label">{{ label }}</span>
      <span v-if="phase" class="phase">{{ phase }}</span>
    </span>
    <span v-if="counted" class="count">{{ done }} of {{ total }}</span>
    <span v-if="elapsed" class="time" aria-hidden="true">{{ elapsed }}</span>
    <span v-if="counted && !inline" class="bar" aria-hidden="true"><i :style="{ width: `${pct}%` }" /></span>
  </div>
</template>

<style scoped>
.pn-working {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 4px var(--pn-space-3);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.nib {
  width: 14px;
  height: 14px;
  border-radius: 3px;
  background: var(--pn-hatch-fine);
  background-size: 6px 6px;
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.is-working .nib {
  animation: pn-nib 900ms linear infinite;
}

.is-queued .nib {
  background: none;
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.is-stopped .nib {
  background: var(--pn-danger-soft);
  box-shadow: inset 0 0 0 1.5px var(--pn-danger);
}

.is-done .nib {
  background: var(--pn-graphite);
}

.what {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 var(--pn-space-2);
  min-width: 0;
}

.label {
  color: var(--pn-text);
}

.is-stopped .label {
  color: var(--pn-danger);
}

.phase {
  color: var(--pn-text-faint);
}

.phase::before {
  content: '·';
  margin-right: var(--pn-space-2);
}

.count,
.time {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
  white-space: nowrap;
}

.bar {
  grid-column: 2 / -1;
  height: 3px;
  border-radius: 2px;
  background: var(--pn-border);
  overflow: hidden;
}

.bar i {
  display: block;
  height: 100%;
  background: var(--pn-graphite);
  transition: width var(--pn-dur-3) var(--pn-ease);
}

.inline {
  display: inline-grid;
  font-size: var(--pn-text-xs);
}

.inline .nib {
  width: 11px;
  height: 11px;
}

@keyframes pn-nib {
  to {
    background-position: 6px 0;
  }
}
</style>
