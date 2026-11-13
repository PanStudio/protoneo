<script setup lang="ts">
// One agenda item: the pick, who it involves, the quote or the scores behind it,
// and the chair's own words if they want to put it differently.
import { computed } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import PCite from '../../../kernel/record/PCite.vue'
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

const citation = computed(() => {
  const { span_id: spanId, quote } = props.item
  return spanId ? { spanId, eventId: props.item.event_ids?.[0] ?? null, quote: quote ?? '', status: verification.value ?? 'not_checked' } : null
})
</script>

<template>
  <li class="row pn-card" :class="{ picked, settled }">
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
            <span class="seat pn-who" :style="{ '--who': people.color(s.participantId) }">{{ people.short(s.participantId) }}</span>
            <PScoreCell :value="s.value" :min="scores.min" :max="scores.max" :title="people.label(s.participantId)" />
          </li>
        </ul>
        <span v-if="spread" class="spread"><span aria-hidden="true">◆</span> {{ spread }}</span>
      </div>

      <PCite v-if="item.quote" class="cited" :quote="item.quote" :status="verification" :citation="citation" :lines="3" />

      <p v-if="showRaised || ask.length" class="seats">
        <span v-if="showRaised">
          Raised by <b v-for="id in raisedBy" :key="id" class="pn-who" :style="{ '--who': people.color(id) }">{{ people.short(id) }}</b>
        </span>
        <span v-if="ask.length">
          Goes to <b v-for="id in ask" :key="id" class="pn-who" :style="{ '--who': people.color(id) }">{{ people.short(id) }}</b>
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
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4);
  transition: border-color var(--pn-dur-1) var(--pn-ease);
}

/* The chair's pick is the human's mark on the agenda: a solid ink edge. */
.row.picked {
  border-left: var(--pn-rule-own) solid var(--pn-own-you);
  padding-left: calc(var(--pn-space-4) - var(--pn-rule-own) + 1px);
}

.row:not(.picked, .settled):hover {
  border-color: var(--pn-border-control);
}

.row.settled:not(.picked) {
  background: none;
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
  margin: 5px 6px 0 2px;
  border: 1.5px solid var(--pn-text-faint);
  border-radius: 2px;
}

.box.on {
  border-color: var(--pn-own-you);
  background: var(--pn-own-you);
}

.pick {
  align-items: flex-start;
}

.pick input {
  margin: 3px 4px 0 0;
  flex: none;
}

.title {
  font-size: var(--pn-text-md);
  font-weight: 500;
  line-height: 1.4;
  letter-spacing: -0.006em;
  overflow-wrap: anywhere;
}

.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding-left: 28px;
  min-width: 0;
}

.body:empty {
  display: none;
}

.detail {
  max-width: 76ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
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

/* Disagreement is a shape: the diamond carries the signal, the words stay in ink. */
.spread {
  font-size: var(--pn-text-sm);
  font-weight: 550;
}

.spread span {
  color: var(--pn-signal);
}

.cited {
  max-width: 76ch;
}

.seats {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-1) var(--pn-space-5);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.seats b {
  margin-left: var(--pn-space-2);
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.note {
  max-width: 76ch;
}
</style>
