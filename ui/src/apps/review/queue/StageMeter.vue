<script setup lang="ts">
// Nine pipeline stages as a row of ticks: done is ink, the current stage is
// solid when it waits for you and hatched while the panel works, the rest are
// hairlines; a finished paper is ink to the end. The words sit beside it, so the meter never carries meaning alone.
import { computed } from 'vue'

const props = defineProps<{ summary: string; yours?: boolean; failed?: boolean; live?: boolean; finished?: boolean }>()
const parts = computed(() => {
  const m = /^Stage (\d+) of (\d+) · (.+)$/.exec(props.summary)
  if (m) return { n: Number(m[1]), total: Number(m[2]), label: m[3]!, step: `Stage ${m[1]} of ${m[2]}` }
  const [head, ...rest] = props.summary.split(' · ')
  return { n: 0, total: 9, label: head ?? props.summary, step: rest.join(' · ') }
})
</script>

<template>
  <div :class="['meter', { yours, failed, live }]">
    <div class="words">
      <span class="label">{{ parts.label }}</span>
      <span v-if="parts.step" class="step">{{ parts.step }}</span>
    </div>
    <div v-if="parts.n" class="ticks" aria-hidden="true">
      <span v-for="i in parts.total" :key="i" :class="['tick', { done: i < parts.n || (finished && i === parts.n), now: i === parts.n && !finished }]" />
    </div>
  </div>
</template>

<style scoped>
.meter {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
}

.words {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: 8px;
}

.label {
  font-size: var(--pn-text-sm);
  font-weight: 500;
  color: var(--pn-text);
  text-wrap: balance;
}

.yours .label::before {
  content: '';
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 7px;
  border-radius: 1px;
  background: var(--pn-own-you);
  transform: translateY(-1px);
}

.failed .label {
  color: var(--pn-danger);
}

.step {
  font-size: 12.5px;
  color: var(--pn-text-faint);
  font-variant-numeric: tabular-nums;
}

.ticks {
  display: flex;
  gap: 2px;
  max-width: 132px;
}

.tick {
  flex: 1;
  height: 4px;
  border-radius: 1px;
  background: var(--pn-border);
}

.tick.done {
  background: var(--pn-text-faint);
}

.tick.now {
  background: var(--pn-hatch);
  background-size: 7.07px 7.07px;
  outline: 1px solid var(--pn-own-panel);
  outline-offset: -1px;
}

.yours .tick.now {
  background: var(--pn-own-you);
  outline: 0;
}

.live .tick.now {
  animation: pn-march var(--pn-dur-march) linear infinite;
}

@media (prefers-reduced-motion: reduce) {
  .live .tick.now {
    animation: none;
  }
}
</style>
