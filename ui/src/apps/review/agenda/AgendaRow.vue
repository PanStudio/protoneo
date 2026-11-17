<script setup lang="ts">
// One agenda item (spec 09): the panel's proposal in pencil until you pick it,
// then inked as yours. It shows who raised it, the quote or the scores behind
// it, who it goes to, and takes your own words if you want to put it differently.
import { computed } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import PCite from '../../../kernel/record/PCite.vue'
import { unsupportedNumbers, useSourceNoun } from '../../../kernel/record/verify'
import type { Roster } from '../../../kernel/run/display'
import PExchange, { type ExchangeState } from '../../../kernel/ui/PExchange.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import { agendaHeadline, type AgendaItem, type ContestedScores } from './model'

const props = defineProps<{ item: AgendaItem; picked: boolean; people: Roster; scores: ContestedScores | null; disabled: boolean; settled?: boolean }>()
const note = defineModel<string>('note', { default: '' })
const emit = defineEmits<{ toggle: [on: boolean] }>()

const record = useRecord()
const noun = useSourceNoun()

const KINDS: Record<string, string> = { contested: 'Split score', weakness: 'Concern', strength: 'Strength', reject_case: 'Case for rejection', unverified: `Quote not in the ${noun()}` }

const ask = computed(() => props.people.ids.filter((id) => props.item.ask?.includes(id)))
const raisedBy = computed(() => props.people.ids.filter((id) => props.item.speakers?.includes(id)))
// Only a claim's author raises it; a contested criterion is every seat's.
const showRaised = computed(() => props.item.kind !== 'contested' && raisedBy.value.length > 0)
const who = computed(() => (showRaised.value ? raisedBy.value.map((id) => props.people.short(id)).join(', ') : 'The panel'))
const source = computed(() => record?.event(props.item.event_ids?.[0] ?? '') ?? null)
// The API files a claim whose quotes all match but miss a number it states as a
// failed quote; the record says which it is.
const numbers = computed(() => {
  const ev = source.value
  const held = props.item.kind === 'unverified' && !!ev && ev.citations.every((c) => c.status === 'verified')
  return held ? unsupportedNumbers(ev.ext) : []
})
const kind = computed(() => (numbers.value.length ? (numbers.value.length === 1 ? 'Number not in the quote' : 'Numbers not in the quotes') : (KINDS[props.item.kind] ?? 'Proposal')))
const head = computed(() => {
  const h = agendaHeadline(props.item, source.value?.text)
  if (!numbers.value.length) return h
  return { ...h, why: `The claim states ${numbers.value.join(', ')}, which its quoted words do not contain, so the synthesis excludes it unless another panelist supports it with a verified quote.` }
})
const verification = computed(() => source.value?.citations.find((c) => c.spanId === props.item.span_id)?.status ?? source.value?.verification ?? null)
const spread = computed(() => {
  const n = props.scores?.spread
  if (n === null || n === undefined) return null
  return n === 1 ? '1 point apart' : `${n} points apart`
})
// Picked is yours; once the gate passed, what you left out was set aside by you.
const state = computed<ExchangeState>(() => (props.picked ? 'accepted' : props.settled ? 'rejected' : 'idle'))

const citation = computed(() => {
  const { span_id: spanId, quote } = props.item
  return spanId ? { spanId, eventId: props.item.event_ids?.[0] ?? null, quote: quote ?? '', status: verification.value ?? 'not_checked' } : null
})
</script>

<template>
  <li :class="['row', { picked, settled }]">
    <PExchange
      :kind="kind"
      :state="state"
      :who="who"
      :title="head.title"
      :statuses="item.quote ? [verification] : null"
      :lines="0"
      dense
    >
      <p v-if="head.why" class="detail why">{{ head.why }}</p>
      <p v-if="head.more" class="detail">{{ head.more }}</p>

      <div v-if="scores && scores.seats.length" class="scores">
        <ul aria-label="Scores on this criterion">
          <li v-for="s in scores.seats" :key="s.participantId">
            <span class="seat pn-who" :style="{ '--who': people.color(s.participantId) }"><span class="name">{{ people.short(s.participantId) }}</span></span>
            <PScoreCell :value="s.value" :min="scores.min" :max="scores.max" :title="people.label(s.participantId)" />
          </li>
        </ul>
        <span v-if="spread" class="spread"><i class="diamond" aria-hidden="true" /> {{ spread }}</span>
      </div>

      <p v-if="ask.length" class="to">
        Goes to <b v-for="id in ask" :key="id" class="pn-who" :style="{ '--who': people.color(id) }">{{ people.short(id) }}</b>
      </p>

      <template #aside>
        <span class="kind">{{ kind }}</span>
      </template>
      <template v-if="item.quote" #quotes>
        <PCite class="cited" :quote="item.quote" :status="verification" :citation="citation" :lines="3" />
      </template>
      <template v-if="picked && !settled" #note>
        <label class="mine">
          <span class="pn-label"><span class="pn-sign pn-sign--ink" aria-hidden="true" /> In your words</span>
          <input v-model="note" class="pn-input" type="text" :disabled="disabled" :aria-label="`Your own words for ${head.title}`" placeholder="Ask it your own way (optional)" title="Your words replace the default question to the panel" />
        </label>
      </template>
      <template v-if="!settled" #actions>
        <label :class="['pick', { on: picked }]">
          <input type="checkbox" :checked="picked" :disabled="disabled" @change="emit('toggle', ($event.target as HTMLInputElement).checked)" />
          <span>{{ picked ? 'On your agenda' : 'Put on the agenda' }}</span>
        </label>
      </template>
    </PExchange>
    <span v-if="settled" class="pn-sr-only">{{ picked ? 'Sent to the debate' : 'Stayed in the record' }}</span>
  </li>
</template>

<style scoped>
.row {
  list-style: none;
  min-width: 0;
}

.row :deep(.pn-x .title) {
  max-width: 62ch;
  overflow-wrap: anywhere;
}

.settled:not(.picked) :deep(.pn-x) {
  opacity: 0.86;
}

.kind {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 550;
  white-space: nowrap;
}

.detail {
  margin: 0 0 var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

/* Why it is on the agenda is the system's note, set apart from the seat's words. */
.why {
  font-size: var(--pn-text-xs);
}

.scores {
  container: agenda-scores / inline-size;
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: var(--pn-space-2) var(--pn-space-4);
  margin: 0 0 var(--pn-space-2);
}

.scores ul {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.scores li {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.seat {
  font-size: var(--pn-text-xs);
  font-weight: 500;
}

/* Too narrow for one row of seats: two even columns, each seat beside its score,
   rather than a ragged wrap that strands the last seat. */
@container agenda-scores (max-width: 30rem) {
  .scores ul {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--pn-space-2) var(--pn-space-4);
    width: 100%;
  }

  .scores li {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: var(--pn-space-2);
    min-width: 0;
  }

  .seat {
    min-width: 0;
  }

  .name {
    overflow: hidden;
    text-overflow: ellipsis;
  }
}

/* Disagreement is a shape: the diamond carries the signal, the words stay plain. */
.spread {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--pn-text-sm);
  font-weight: 600;
}

.diamond {
  width: 8px;
  height: 8px;
  background: var(--pn-signal);
  transform: rotate(45deg);
}

.to {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-2);
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.to b {
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.mine {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 76ch;
}

.mine .pn-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-ink);
}

/* The pick is your control: an ink box once ticked. */
.pick {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: var(--pn-control-height-sm);
  padding: 0 12px 0 10px;
  border-radius: var(--pn-radius);
  box-shadow: inset 0 0 0 1px var(--pn-border-control);
  background: var(--pn-surface);
  font-size: var(--pn-text-sm);
  font-weight: 550;
  cursor: pointer;
}

.pick input {
  margin: 0;
  accent-color: var(--pn-ink);
}

.pick.on {
  box-shadow: inset 0 0 0 1.5px var(--pn-ink);
  color: var(--pn-ink);
}

.pick:has(input:focus-visible) {
  outline: var(--pn-focus-ring);
  outline-offset: 2px;
}

.pick:has(input:disabled) {
  opacity: 0.6;
  cursor: default;
}
</style>
