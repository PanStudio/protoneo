<script setup lang="ts">
// Questions to start with: the review's own first, each saying why and hanging on
// its passage, then what a careful reviewer asks of any paper. Before the first
// answer they are the panel's opening; after it they fold into "Ask next" above
// the composer, less what has been asked.
import { ref } from 'vue'
import PIcon from '../ui/PIcon.vue'
import type { AskLead } from './leads'

defineProps<{ review: readonly AskLead[]; any: readonly AskLead[]; noun: string; compact?: boolean }>()
const emit = defineEmits<{ ask: [lead: AskLead] }>()
const open = ref(false)

function pick(lead: AskLead): void {
  open.value = false
  emit('ask', lead)
}
</script>

<template>
  <details v-if="compact" class="next" :open="open" @toggle="open = ($event.target as HTMLDetailsElement).open">
    <summary>
      <PIcon name="right" :size="12" class="turn" />Ask next <span class="pn-num n">{{ review.length + any.length }}</span>
    </summary>
    <div class="leads folded">
      <div v-if="review.length" role="group" aria-label="From this review" class="group">
        <p class="pn-label" aria-hidden="true">From this review</p>
        <button v-for="l in review" :key="l.title" type="button" class="lead" :title="l.question" @click="pick(l)">
          <span class="q">{{ l.title }}</span><span class="why">{{ l.why }}</span>
        </button>
      </div>
      <div v-if="any.length" role="group" :aria-label="`Of any ${noun}`" class="group">
        <p class="pn-label" aria-hidden="true">Of any {{ noun }}</p>
        <button v-for="l in any" :key="l.title" type="button" class="lead" :title="l.question" @click="pick(l)">
          <span class="q">{{ l.title }}</span>
        </button>
      </div>
    </div>
  </details>

  <div v-else class="leads">
    <div v-if="review.length" role="group" aria-label="From this review" class="group">
      <p class="pn-label" aria-hidden="true">From this review</p>
      <button v-for="l in review" :key="l.title" type="button" class="lead start" :title="l.question" @click="pick(l)">
        <span class="text"><span class="q">{{ l.title }}</span><span class="why">{{ l.why }}</span></span>
        <PIcon name="right" :size="14" />
      </button>
    </div>
    <div role="group" :aria-label="review.length ? `Of any ${noun}` : 'Start with'" class="group">
      <p class="pn-label" aria-hidden="true">{{ review.length ? `Of any ${noun}` : 'Start with' }}</p>
      <button v-for="l in any" :key="l.title" type="button" class="lead start" :title="l.question" @click="pick(l)">
        <span class="text"><span class="q">{{ l.title }}</span></span>
        <PIcon name="right" :size="14" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.leads {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.group .pn-label {
  margin: 0;
  padding-inline: var(--pn-space-1);
}

.lead {
  border: 0;
  background: none;
  color: var(--pn-text);
  text-align: left;
  cursor: pointer;
}

.start {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-height: var(--pn-control-height-lg);
  padding: var(--pn-space-2) var(--pn-space-3);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font);
  transition: border-color var(--pn-dur-1) var(--pn-ease), box-shadow var(--pn-dur-1) var(--pn-ease);
}

.start .text {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.q {
  text-wrap: pretty;
}

.why {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.start :deep(.pn-icon) {
  flex: none;
  color: var(--pn-text-faint);
}

.start:hover {
  border-color: var(--pn-border-control);
  box-shadow: var(--pn-shadow-control);
}

.start:hover :deep(.pn-icon) {
  color: var(--pn-text);
}

.lead:focus-visible,
summary:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: 1px;
}

/* Folded above the composer once the conversation has begun. */
.next summary {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-1);
  min-height: 28px;
  padding: 0 var(--pn-space-2) 0 var(--pn-space-1);
  border-radius: var(--pn-radius-sm);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 500;
  list-style: none;
  cursor: pointer;
}

.next summary::-webkit-details-marker {
  display: none;
}

.next summary:hover {
  background: var(--pn-desk-hover);
  color: var(--pn-text);
}

.turn {
  transition: transform var(--pn-dur-1) var(--pn-ease);
}

.next[open] .turn {
  transform: rotate(90deg);
}

.n {
  color: var(--pn-text-faint);
}

.folded {
  gap: var(--pn-space-3);
  max-height: min(40vh, 20rem);
  margin-top: var(--pn-space-1);
  padding: var(--pn-space-2) 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.folded > .group {
  gap: 0;
}

.folded > .group > .lead {
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding: 6px var(--pn-space-2);
  border-radius: var(--pn-radius-sm);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font);
}

.folded > .group > .lead:hover {
  background: var(--pn-desk-hover);
}

@media (prefers-reduced-motion: reduce) {
  .turn {
    transition: none;
  }
}
</style>
