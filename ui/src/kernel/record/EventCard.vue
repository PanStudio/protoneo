<script setup lang="ts">
// One ledger event, readable: who said what, of what kind, with its quotes
// and their check. The block carries its writer's ink (hatched for a model,
// solid for a person); the series dot marks the seat. Quotes open their span.
import { computed } from 'vue'
import type { LedgerEntry } from '../run/adapters'
import POwn from '../ui/POwn.vue'
import { useRecord } from './context'
import PCite from './PCite.vue'
import { unsupportedNumbers } from './verify'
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
const human = computed(() => record?.roster.human?.(props.entry.speaker) ?? false)
const numbers = computed(() => unsupportedNumbers(props.entry.ext))
</script>

<template>
  <POwn :by="human ? 'you' : 'panel'" :label="who" bare :class="['event', { compact, invalid: entry.valid === false }]">
    <header class="head">
      <span class="dot" :style="{ background: color }" aria-hidden="true" />
      <b>{{ who }}</b>
      <span class="pn-faint">{{ kind }}<template v-if="entry.criterionId"> · {{ entry.criterionId.replace(/_/g, ' ') }}</template></span>
      <span v-if="value !== null" class="value pn-mono">{{ value }}</span>
      <span class="id pn-mono">{{ entry.eventId }}</span>
    </header>
    <p class="text">{{ entry.text }}</p>
    <div v-if="tags.length || entry.valid === false || numbers.length" class="tags">
      <span v-if="entry.valid === false" class="tag bad">Withdrawn</span>
      <VerifyMark v-if="numbers.length" status="partially_verified" :numbers="numbers" />
      <span v-for="t in tags" :key="t" class="tag">{{ t }}</span>
    </div>
    <ul v-if="entry.citations.length" class="cites">
      <li v-for="(c, i) in entry.citations" :key="i">
        <PCite :quote="c.quote" :status="c.status" :citation="c" :lines="compact ? 2 : 4" />
      </li>
    </ul>
  </POwn>
</template>

<style scoped>
.event {
  font-size: var(--pn-text-sm);
}

.event :deep(.body) {
  display: flex;
  flex-direction: column;
  gap: 6px;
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
  color: var(--pn-text-muted);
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


.compact .text {
  display: -webkit-box;
  -webkit-line-clamp: 4;
  line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
