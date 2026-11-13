<script setup lang="ts">
// How sure a machine says it is (spec 09, the exchange). Three pencil steps and
// a word; never a bare percentage, which reads as more precise than it is.
// Unknown is said, not hidden.
import { computed } from 'vue'

export type ConfidenceLevel = 'low' | 'medium' | 'high'

const props = withDefaults(
  defineProps<{
    level?: ConfidenceLevel | null
    /** 0 to 1; mapped to a level when no level is given. */
    value?: number | null
    /** Replaces the word, e.g. "Seats disagree". */
    label?: string
    /** Hide the word and keep the steps (dense tables). */
    bare?: boolean
  }>(),
  { level: null, value: null, label: undefined },
)

const WORDS: Record<ConfidenceLevel, string> = { low: 'Unsure', medium: 'Fairly sure', high: 'Sure' }
const resolved = computed<ConfidenceLevel | null>(() => {
  if (props.level) return props.level
  if (props.value === null || !Number.isFinite(props.value)) return null
  return props.value < 0.45 ? 'low' : props.value < 0.8 ? 'medium' : 'high'
})
const filled = computed(() => (resolved.value === 'high' ? 3 : resolved.value === 'medium' ? 2 : resolved.value === 'low' ? 1 : 0))
const word = computed(() => props.label ?? (resolved.value ? WORDS[resolved.value] : 'Certainty not given'))
const tip = computed(() => (props.value !== null && Number.isFinite(props.value) ? `${word.value} (${Math.round(props.value! * 100)}% as stated by the model)` : word.value))
</script>

<template>
  <span :class="['pn-conf', resolved ? `is-${resolved}` : 'is-none']" :title="tip">
    <span class="steps" aria-hidden="true"><i v-for="n in 3" :key="n" :class="{ on: n <= filled }" /></span>
    <span :class="bare ? 'pn-sr-only' : 'word'">{{ word }}</span>
  </span>
</template>

<style scoped>
.pn-conf {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
  white-space: nowrap;
}

.steps {
  display: inline-flex;
  align-items: flex-end;
  gap: 2px;
  height: 12px;
}

.steps i {
  width: 4px;
  border-radius: 1px;
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.steps i:nth-child(1) {
  height: 5px;
}

.steps i:nth-child(2) {
  height: 8px;
}

.steps i:nth-child(3) {
  height: 12px;
}

.steps i.on {
  background: var(--pn-graphite);
}

.is-none .steps i {
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.is-low .word {
  color: var(--pn-warn);
}
</style>
