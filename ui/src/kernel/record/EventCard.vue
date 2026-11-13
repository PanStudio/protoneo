<script setup lang="ts">
// One ledger event, readable: who said what, of what kind, with its quotes
// and their check. A model's event is pencil: a hatched rule and the pencil
// sign; a person's is ink: a solid rule, the ink sign and full contrast. The
// series dot marks the seat. Quotes open their span.
import { computed } from 'vue'
import type { LedgerEntry } from '../run/adapters'
import { useRecord } from './context'
import PCite from './PCite.vue'
import SeatText from './SeatText.vue'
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
  <article :class="['event', human ? 'by-you' : 'by-machine', { compact, invalid: entry.valid === false }]">
    <header class="head">
      <span :class="['pn-sign', human ? 'pn-sign--ink' : 'pn-sign--pencil']" aria-hidden="true" />
      <span class="pn-sr-only">{{ human ? 'A person:' : 'From a machine:' }}</span>
      <span class="dot" :style="{ background: color }" aria-hidden="true" />
      <b>{{ who }}</b>
      <span class="pn-faint">{{ kind }}<template v-if="entry.criterionId"> · {{ entry.criterionId.replace(/_/g, ' ') }}</template></span>
      <span v-if="value !== null" class="value pn-mono">{{ value }}</span>
      <span class="id pn-mono">{{ entry.eventId }}</span>
    </header>
    <p class="text"><SeatText :text="entry.text" :speaker="entry.speaker" /></p>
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
  </article>
</template>

<style scoped>
.event {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding-left: calc(var(--pn-space-3) + 3px);
  font-size: var(--pn-text-sm);
}

/* The writer's rule: hatched pencil for a model, solid ink for a person. */
.event::before {
  content: '';
  position: absolute;
  inset: 2px auto 2px 0;
  width: 3px;
  border-radius: 2px;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.by-you::before {
  background: var(--pn-ink);
  box-shadow: none;
}

.by-machine .text {
  color: var(--pn-text-muted);
}

.by-you b {
  color: var(--pn-ink);
}

.by-you .text {
  font-weight: 500;
}

.head {
  display: flex;
  align-items: center;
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


.event.compact .text {
  display: -webkit-box;
  -webkit-line-clamp: 4;
  line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
