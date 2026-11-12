<script setup lang="ts">
// One agenda item: the pick, who it involves, the quote or the scores behind it,
// and the chair's own words if they want to put it differently.
import { computed } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import type { Roster } from '../../../kernel/run/display'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { AgendaItem, ContestedScores } from './model'

const props = defineProps<{ item: AgendaItem; picked: boolean; people: Roster; scores: ContestedScores | null; disabled: boolean; settled?: boolean }>()
const note = defineModel<string>('note', { default: '' })
const emit = defineEmits<{ toggle: [on: boolean] }>()

const record = useRecord()

const ask = computed(() => props.people.ids.filter((id) => props.item.ask?.includes(id)))
const raisedBy = computed(() => props.people.ids.filter((id) => props.item.speakers?.includes(id)))
// Only a claim's author raises it; a contested criterion is every seat's.
const showRaised = computed(() => props.item.kind !== 'contested' && raisedBy.value.length > 0)
const showDetail = computed(() => !!props.item.detail && !props.item.title.includes(props.item.detail))
const source = computed(() => record?.event(props.item.event_ids?.[0] ?? '') ?? null)
const verification = computed(() => source.value?.citations.find((c) => c.spanId === props.item.span_id)?.status ?? source.value?.verification ?? null)
const spread = computed(() => {
  const n = props.scores?.spread
  if (n === null || n === undefined) return null
  return n === 1 ? '1 point apart' : `${n} points apart`
})

function openQuote(): void {
  const { span_id: spanId, quote } = props.item
  if (spanId) record?.openCitation({ spanId, eventId: props.item.event_ids?.[0] ?? null, quote: quote ?? '', status: verification.value ?? 'not_checked' })
}
</script>

<template>
  <li class="row" :class="{ picked, settled }">
    <p v-if="settled" class="pick done">
      <span :class="['box', { on: picked }]" aria-hidden="true" />
      <span class="title">{{ item.title }}</span>
      <span class="pn-sr-only">{{ picked ? 'Sent to the debate' : 'Stayed in the record' }}</span>
    </p>
    <label v-else class="pn-check pick">
      <input type="checkbox" :checked="picked" :disabled="disabled" @change="emit('toggle', ($event.target as HTMLInputElement).checked)" />
      <span class="title">{{ item.title }}</span>
    </label>
    <div class="body">
      <p v-if="showDetail" class="detail">{{ item.detail }}</p>

      <div v-if="scores && scores.seats.length" class="scores">
        <ul aria-label="Scores on this criterion">
          <li v-for="s in scores.seats" :key="s.participantId">
            <span class="seat" :style="{ color: people.color(s.participantId) }">{{ people.short(s.participantId) }}</span>
            <PScoreCell :value="s.value" :min="scores.min" :max="scores.max" :title="people.label(s.participantId)" />
          </li>
        </ul>
        <span v-if="spread" class="spread">{{ spread }}</span>
      </div>

      <div v-if="item.quote" class="cited">
        <button type="button" class="quote" :disabled="!item.span_id" title="Open this passage on the paper" @click="openQuote">“{{ item.quote }}”</button>
        <VerifyMark :status="verification" />
      </div>

      <p v-if="showRaised || ask.length" class="seats">
        <span v-if="showRaised">
          Raised by <b v-for="id in raisedBy" :key="id" :style="{ color: people.color(id) }">{{ people.short(id) }}</b>
        </span>
        <span v-if="ask.length">
          Goes to <b v-for="id in ask" :key="id" :style="{ color: people.color(id) }">{{ people.short(id) }}</b>
        </span>
      </p>

      <input v-if="picked && !settled" v-model="note" class="pn-input note" type="text" :disabled="disabled" :aria-label="`Your own words for ${item.title}`" placeholder="Ask it your own way (optional)" title="Your words replace the default question to the panel" />
    </div>
  </li>
</template>

<style scoped>
.row {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding: var(--pn-space-3) 0;
  border-top: 1px solid var(--pn-border);
}

.row:first-child {
  border-top: 0;
}

/* The chair's pick is the human's mark on the agenda: a solid ink rule. */
.row.picked {
  margin-left: calc(-1 * var(--pn-space-3));
  padding-left: calc(var(--pn-space-3) - 3px);
  border-left: 3px solid var(--pn-own-you);
}

.row.picked .title {
  font-weight: 600;
}

.done {
  display: flex;
  gap: var(--pn-space-2);
  margin: 0;
}

.box {
  flex: none;
  width: 12px;
  height: 12px;
  margin: 5px 4px 0 2px;
  border: 1.5px solid var(--pn-text-faint);
}

.box.on {
  border-color: var(--pn-own-you);
  background: var(--pn-own-you);
}

.pick {
  min-height: var(--pn-control-height);
  align-items: center;
}

.pick input {
  margin: 0;
  flex: none;
}

.title {
  font-weight: 500;
  overflow-wrap: anywhere;
}

.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-left: 28px;
  min-width: 0;
}

.detail {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  overflow-wrap: anywhere;
}

.scores {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: var(--pn-space-2) var(--pn-space-4);
}

.scores ul {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.scores li {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.seat {
  font-size: var(--pn-text-xs);
  font-weight: 500;
}

.spread {
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  font-weight: 500;
  text-decoration: underline 2px var(--pn-signal);
  text-underline-offset: 3px;
}

.cited {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px var(--pn-space-2);
}

.quote {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: italic 400 var(--pn-text-md) / 1.5 var(--pn-font-read);
  text-align: left;
  overflow-wrap: anywhere;
  cursor: pointer;
}

.quote:disabled {
  color: var(--pn-text-muted);
  cursor: default;
}

.quote:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.seats {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-4);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.seats b {
  font-weight: 500;
  margin-left: 6px;
}

.note {
  font-size: var(--pn-text-sm);
}
</style>
