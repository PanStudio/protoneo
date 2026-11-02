<script setup lang="ts">
// The argument map's shape language at text size: claim circle, question down,
// challenge up, answer square, concession diamond, note bar. Hollow means the quote
// failed the check.
import { computed } from 'vue'

const props = defineProps<{ kind: string; hollow?: boolean; color: string }>()

const SHAPES: Record<string, string> = {
  challenge: 'M7 1 L13 12 L1 12 Z',
  correction: 'M7 1 L13 12 L1 12 Z',
  question: 'M7 13 L13 2 L1 2 Z',
  answer: 'M2 2 h10 v10 h-10 Z',
  concession: 'M7 1 L13 7 L7 13 L1 7 Z',
  decision: 'M5 1 h4 v12 h-4 Z',
  synthesis: 'M5 1 h4 v12 h-4 Z',
  note: 'M5 1 h4 v12 h-4 Z',
  stance: 'M4 4 h6 v6 h-6 Z',
}
const shape = computed(() => SHAPES[props.kind] ?? null)
</script>

<template>
  <svg class="mark" viewBox="0 0 14 14" width="14" height="14" aria-hidden="true" :style="{ color }">
    <path v-if="shape" :d="shape" :fill="hollow ? 'none' : 'currentColor'" stroke="currentColor" stroke-width="1.4" />
    <circle v-else cx="7" cy="7" r="5" :fill="hollow ? 'none' : 'currentColor'" stroke="currentColor" stroke-width="1.4" />
  </svg>
</template>

<style scoped>
.mark {
  flex: none;
  margin-top: 3px;
}
</style>
