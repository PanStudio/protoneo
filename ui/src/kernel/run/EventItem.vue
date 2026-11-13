<script setup lang="ts">
// One ledger event: kind, text, stance value and citations. Flagged
// verification is always visible (rule 6).
import { computed } from 'vue'
import { formatValue, type CitationSelection, type LedgerEntry } from './adapters'
import { eventText, isFlagged, verificationLabel, verificationTone, type Roster } from './display'
import EventRef from '../record/EventRef.vue'
import PCite from '../record/PCite.vue'
import SeatText from '../record/SeatText.vue'
import SynthesisView from '../record/SynthesisView.vue'
import { readSynthesis } from '../record/synthesis'
import { unsupportedNumbers } from '../record/verify'

const props = withDefaults(defineProps<{ event: LedgerEntry; roster: Roster; showSpeaker?: boolean }>(), {
  showSpeaker: false,
})
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()
// Citations that point at other ledger events render as event links; quotes
// of the source stay as buttons that open the span.
const refIds = computed(() => props.event.citations.filter((c) => !c.quote && !c.spanId && c.eventId).map((c) => c.eventId!))
const quoted = computed(() => props.event.citations.filter((c) => c.quote || c.spanId))
const synthesis = computed(() => readSynthesis(props.event.ext))
const numbers = computed(() => unsupportedNumbers(props.event.ext))
const tags = computed(() => props.event.tags.filter((t) => !(synthesis.value && t === 'synthesis')))

const flagged = computed(() => isFlagged(props.event.verification))
const invalid = computed(() => props.event.valid === false)
const addressed = computed(() => props.event.addressedTo.map((id) => props.roster.label(id)).join(', '))
</script>

<template>
  <div class="event" :class="{ flagged, invalid }">
    <div class="head">
      <span class="kind">{{ event.kind }}</span>
      <span v-if="showSpeaker" class="speaker">
        <span class="pn-dot" :style="{ background: roster.color(event.speaker) }" />
        {{ roster.label(event.speaker) }}
      </span>
      <span v-if="event.criterionId" class="criterion">
        {{ event.criterionId }}<template v-if="event.value !== null">: <strong>{{ formatValue(event.value) }}</strong></template>
        <template v-if="event.confidence !== null"> ({{ Math.round(event.confidence * 100) }}%)</template>
      </span>
      <span v-if="addressed" class="to">to {{ addressed }}</span>
      <span v-for="tag in tags" :key="tag" class="pn-badge">{{ tag }}</span>
      <span v-if="verificationLabel(event.verification)" class="pn-badge" :data-tone="verificationTone(event.verification)">
        {{ verificationLabel(event.verification) }}
      </span>
      <span v-if="invalid" class="pn-badge" data-tone="danger">Withdrawn</span>
      <span class="seq">{{ event.eventId }}</span>
    </div>
    <p v-if="event.text" class="text"><SeatText :text="eventText(event)" :speaker="event.speaker" /></p>
    <SynthesisView v-if="synthesis" :synthesis="synthesis" :speaker="event.speaker" compact />
    <p v-else-if="refIds.length" class="refs">
      <span class="pn-faint">Draws on</span>
      <EventRef v-for="id in refIds" :key="id" :ids="[id]" :label="id" />
    </p>
    <ul v-if="quoted.length > 0" class="cites">
      <li v-for="(citation, i) in quoted" :key="i">
        <PCite
          :quote="citation.quote || (citation.spanId ?? '')"
          :status="citation.status"
          :numbers="numbers"
          :lines="2"
          @open="emit('citation', { eventId: event.eventId, citation })"
        />
      </li>
    </ul>
  </div>
</template>

<style scoped>
.event {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 3px solid var(--pn-border);
  background: var(--pn-bg);
  border-radius: 0 var(--pn-radius) var(--pn-radius) 0;
}

.event.flagged {
  border-left-color: var(--pn-warn);
}

.event.invalid .text {
  text-decoration: line-through;
  color: var(--pn-text-faint);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.kind {
  font-weight: 600;
  letter-spacing: 0.03em;
  color: var(--pn-text);
}

.speaker {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.seq {
  margin-left: auto;
  font-family: var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.text {
  margin: 0;
  max-width: 80ch;
  white-space: pre-wrap;
}

.refs {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 6px;
  font-size: var(--pn-text-xs);
}

.cites {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}
</style>
