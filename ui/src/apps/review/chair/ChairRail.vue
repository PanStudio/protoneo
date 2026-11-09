<script setup lang="ts">
// The run's phases in order. State shows as mark, weight and a word for readers
// who cannot rely on color.
import PIcon from '../../../kernel/ui/PIcon.vue'
import type { RailStop, StopState } from './model'

defineProps<{ stops: RailStop[] }>()

const WORDS: Record<StopState, string> = { done: 'done', active: 'in progress', waiting: 'waiting for you', upcoming: 'not started', stopped: 'stopped' }
</script>

<template>
  <ol class="rail" :class="{ focused: stops.some((s) => s.state === 'active' || s.state === 'waiting') }" aria-label="Phases of this run">
    <li v-for="s in stops" :key="s.key" :class="['stop', s.state, { gate: s.gate }]" :aria-current="s.state === 'active' || s.state === 'waiting' ? 'step' : undefined">
      <PIcon v-if="s.state === 'done'" name="check" :size="14" class="mark-icon" />
      <span v-else class="mark" aria-hidden="true" />
      <span class="name">{{ s.label }}</span>
      <span class="pn-sr-only">, {{ WORDS[s.state] }}</span>
    </li>
  </ol>
</template>

<style scoped>
.rail {
  display: flex;
  flex-wrap: wrap;
  gap: 4px var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
}

.stop {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 24px;
  color: var(--pn-text-faint);
}

.mark {
  width: 10px;
  height: 10px;
  margin: 2px;
  border: 1px solid var(--pn-border-strong);
  flex: none;
}

.gate .mark {
  transform: rotate(45deg);
}

.mark-icon {
  flex: none;
  color: var(--pn-ok);
}

.done {
  color: var(--pn-text-muted);
}

.active,
.waiting,
.stopped {
  font-weight: 600;
  color: var(--pn-text);
}

.active .mark {
  background: var(--pn-accent);
  border-color: var(--pn-accent);
}

.waiting .mark {
  background: var(--pn-warn);
  border-color: var(--pn-warn);
}

.waiting .name {
  color: var(--pn-warn);
}

.stopped .mark {
  background: var(--pn-danger);
  border-color: var(--pn-danger);
}

/* A phone keeps one line: the stage the run is at. */
@media (max-width: 700px) {
  .focused .stop:not([aria-current]) {
    display: none;
  }
}
</style>
