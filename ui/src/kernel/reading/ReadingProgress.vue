<script setup lang="ts">
// Where the reader is in the document, and how much of it they have read: the
// page, then a thin rule with the pages read filled in and a tick at the place.
import { computed } from 'vue'
import type { PdfPosition } from '../source/PdfPane.vue'
import { progressOf, runsOf } from './progress'

const props = defineProps<{ position: PdfPosition; sourceId: string }>()

const progress = computed(() => {
  const p = progressOf(props.sourceId)
  return p && p.pages === props.position.pages ? p : null
})
const runs = computed(() => (progress.value ? runsOf(progress.value.read) : []))
const percent = computed(() => Math.round((progress.value?.share ?? 0) * 100))
const summary = computed(() => {
  const read = progress.value?.read.size ?? 0
  return `${read} of ${props.position.pages} ${props.position.pages === 1 ? 'page' : 'pages'} read, ${Math.round(props.position.fraction * 100)}% through. A page counts once it stays in view for a few seconds.`
})
</script>

<template>
  <span class="progress" :title="summary">
    <span class="pn-num line">p. {{ position.page }} of {{ position.pages }}<span v-if="percent" class="read"> · {{ percent }}% read</span></span>
    <span class="rule" role="img" :aria-label="summary">
      <span v-for="[a, b] in runs" :key="a" class="run" :style="{ left: `${((a - 1) / position.pages) * 100}%`, width: `${((b - a + 1) / position.pages) * 100}%` }" />
      <span class="here" :style="{ left: `${position.fraction * 100}%` }" />
    </span>
  </span>
</template>

<style scoped>
.progress {
  flex: none;
  display: inline-flex;
  flex-direction: column;
  gap: 3px;
  width: var(--pn-place-w);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.line {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.read {
  color: var(--pn-text-faint);
}

.rule {
  position: relative;
  display: block;
  height: 2px;
  background: var(--pn-border);
}

.run {
  position: absolute;
  top: 0;
  bottom: 0;
  background: var(--pn-text-muted);
}

.here {
  position: absolute;
  top: -2px;
  width: 2px;
  height: 6px;
  margin-left: -1px;
  background: var(--pn-text);
}

/* A narrow column keeps the page and leaves the share read to the tooltip. */
@container doc (max-width: 600px) {
  .read {
    display: none;
  }
}

/* A phone does the same. */
@container surface (max-width: 639px) {
  .progress {
    width: auto;
  }

  .read {
    display: none;
  }
}

@media (prefers-reduced-motion: no-preference) {
  .run {
    transition: width var(--pn-dur-3) var(--pn-ease);
  }
}
</style>
