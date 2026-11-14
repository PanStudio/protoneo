<script setup lang="ts">
// The desk while a document is on its way: a blank sheet where page one will
// lie, at the size it fits to, so the wait has the shape of what comes.
import { useSourceNoun } from '../record/verify'

defineProps<{
  /** What is happening; by default, the source is being opened. */
  label?: string
  /** Pages fill the pane, with no gutters for marks. */
  compact?: boolean
  /** Laid inside a pane that already keeps the scrollbar's room. */
  inPane?: boolean
  /** Laid in the column where the pages will go, rather than over the desk. */
  flow?: boolean
}>()
const noun = useSourceNoun()
</script>

<template>
  <div class="waiting" :class="{ compact, flow, 'in-pane': inPane }">
    <div class="sheet" aria-hidden="true" />
    <p class="label" role="status">{{ label ?? `Opening the ${noun()}` }}</p>
  </div>
</template>

<style scoped>
/* Laid over the desk, so nothing moves when the pages arrive. */
.waiting {
  position: absolute;
  inset: 0;
  z-index: 1;
  overflow: hidden;
  scrollbar-gutter: stable;
  padding-top: 16px;
  background: var(--pn-well);
}

/* A letter page at fit width, between the two 48px mark gutters, never past 200%. */
.sheet {
  width: min(calc(100% - 104px), 1224px);
  aspect-ratio: 612 / 792;
  margin-inline: auto;
  background: var(--pn-page-ground);
  outline: 1px solid var(--pn-border);
}

.waiting.compact {
  padding-top: 0;
}

.waiting.in-pane {
  scrollbar-gutter: auto;
}

.waiting.compact > .sheet {
  width: 100%;
}

/* In the column, the sheet is page one at the width the viewer fits it to. */
.waiting.flow {
  position: relative;
  inset: auto;
  z-index: auto;
  padding-top: 0;
  scrollbar-gutter: auto;
  background: none;
}

.waiting.flow > .sheet {
  width: calc(100% - 8px);
  margin-inline: 0;
}

.waiting.flow > .label {
  top: var(--pn-space-7);
}

.label {
  position: absolute;
  inset-inline: 0;
  top: calc(16px + var(--pn-space-7));
  margin: 0;
  /* Said on the sheet, which stays paper in either theme. */
  color: var(--pn-page-ink);
  font: 500 var(--pn-text-sm) var(--pn-font);
  text-align: center;
  opacity: 0.6;
  animation: breathe 1.6s var(--pn-ease) infinite alternate;
}

@keyframes breathe {
  to {
    opacity: 0.3;
  }
}

@media (prefers-reduced-motion: reduce) {
  .label {
    animation: none;
  }
}
</style>
