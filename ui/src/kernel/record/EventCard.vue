<script setup lang="ts">
// One ledger event, readable: who said what, of what kind, with its quotes
// and their verification. Quotes open their span in the source pane.
import { computed } from 'vue'
import type { LedgerEntry } from '../run/adapters'
import { useRecord } from './context'
import VerifyMark from './VerifyMark.vue'

const props = defineProps<{ entry: LedgerEntry; compact?: boolean }>()
const record = useRecord()

const KINDS: Record<string, string> = {
  claim: 'Claim',
  stance: 'Score',
  challenge: 'Challenge',
  answer: 'Answer',
  concession: 'Concession',
  correction: 'Correction',
  decision: 'Decision',
  note: 'Note',
  question: 'Question',
  synthesis: 'Synthesis',
}
const kind = computed(() => KINDS[props.entry.kind] ?? props.entry.kind.replace(/_/g, ' '))
const who = computed(() => record?.roster.label(props.entry.speaker) ?? props.entry.speaker)
const color = computed(() => record?.roster.color(props.entry.speaker) ?? 'var(--pn-text-faint)')
const tags = computed(() => props.entry.tags.filter((t) => t !== 'synthesis'))
const value = computed(() => (props.entry.value === null || props.entry.value === undefined ? null : String(props.entry.value)))
</script>

<template>
  <article :class="['event', { compact, invalid: entry.valid === false }]">
    <header class="head">
      <span class="dot" :style="{ background: color }" />
      <b :style="{ color }">{{ who }}</b>
      <span class="pn-faint">{{ kind }}<template v-if="entry.criterionId"> · {{ entry.criterionId.replace(/_/g, ' ') }}</template></span>
      <span v-if="value !== null" class="value pn-mono">{{ value }}</span>
      <span class="id pn-mono">{{ entry.eventId }}</span>
    </header>
    <p class="text">{{ entry.text }}</p>
    <div v-if="tags.length || entry.valid === false" class="tags">
      <span v-for="t in tags" :key="t" class="tag">{{ t }}</span>
      <span v-if="entry.valid === false" class="tag bad">withdrawn or superseded</span>
    </div>
    <ul v-if="entry.citations.length" class="cites">
      <li v-for="(c, i) in entry.citations" :key="i">
        <button type="button" class="quote" :disabled="!c.spanId || !record" @click="record?.openCitation(c, $event.currentTarget as HTMLElement)">
          “{{ c.quote }}”
        </button>
        <VerifyMark :status="c.status" />
      </li>
    </ul>
  </article>
</template>

<style scoped>
.event {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: var(--pn-text-sm);
}

.head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  align-self: center;
}

.value {
  padding: 0 5px;
  background: var(--pn-surface-muted);
}

.id {
  margin-left: auto;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.text {
  line-height: 1.55;
}

.invalid .text {
  color: var(--pn-text-faint);
  text-decoration: line-through;
}

.tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.tag {
  font-size: var(--pn-text-xs);
  border: 1px solid var(--pn-border);
  padding: 0 5px;
  color: var(--pn-text-muted);
}

.tag.bad {
  color: var(--pn-danger);
  border-color: currentColor;
}

.cites {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.cites li {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.quote {
  flex: 1;
  text-align: left;
  border: 0;
  border-left: 2px solid var(--pn-border);
  padding: 1px 0 1px 8px;
  background: none;
  color: var(--pn-text);
  font: italic 400 var(--pn-read-size)/1.5 var(--pn-font-read);
  cursor: pointer;
}

.quote:hover:not(:disabled) {
  border-left-color: var(--pn-accent);
  color: var(--pn-accent);
}

.quote:disabled {
  cursor: default;
}

.compact .text {
  display: -webkit-box;
  -webkit-line-clamp: 4;
  line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
