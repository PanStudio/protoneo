<script setup lang="ts">
withDefaults(defineProps<{ lines?: number; height?: string }>(), { lines: 3, height: undefined })
/** A ragged right edge, so the placeholder reads as lines of text and not as a table. */
const WIDTHS = ['100%', '86%', '95%', '78%', '91%']
</script>

<template>
  <div class="pn-skeleton" role="status" aria-busy="true" aria-label="Loading">
    <div v-if="height" class="bar" :style="{ height }" />
    <template v-else>
      <div v-for="i in lines" :key="i" class="bar" :style="{ width: i === lines ? '62%' : WIDTHS[(i - 1) % WIDTHS.length] }" />
    </template>
  </div>
</template>

<style scoped>
.pn-skeleton {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* Lines sketched in pencil while the words are on their way: graphite hatch
   on a ragged measure, breathing slowly. No glossy sweep. */
.bar {
  height: 10px;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-hatch-soft), var(--pn-surface-muted);
  box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--pn-border) 70%, transparent);
  animation: breathe 1.6s var(--pn-ease) infinite alternate;
}

.bar:nth-child(2n) {
  animation-delay: 0.2s;
}

.bar:nth-child(3n) {
  animation-delay: 0.4s;
}

@keyframes breathe {
  from {
    opacity: 1;
  }
  to {
    opacity: 0.45;
  }
}
</style>
