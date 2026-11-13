<script setup lang="ts">
// Where the reader is in the document: the page, and a thin rule for how far through.
import type { PdfPosition } from '../source/PdfPane.vue'

defineProps<{ position: PdfPosition }>()
</script>

<template>
  <span class="progress" :title="`${Math.round(position.fraction * 100)}% through`">
    <span class="pn-num">p. {{ position.page }} of {{ position.pages }}</span>
    <span class="rule" aria-hidden="true"><span :style="{ width: `${position.fraction * 100}%` }" /></span>
  </span>
</template>

<style scoped>
.progress {
  flex: none;
  display: inline-flex;
  flex-direction: column;
  gap: 3px;
  min-width: 96px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.rule {
  display: block;
  height: 2px;
  background: var(--pn-border);
}

.rule > span {
  display: block;
  height: 100%;
  background: var(--pn-text-muted);
}
</style>
