<script setup lang="ts">
// One turn: who spoke, in which phase, with which model, and what it added to
// the ledger. While the turn runs, its live token stream is shown instead.
import { computed, nextTick, ref, watch } from 'vue'
import type { CitationSelection, LedgerEntry } from './adapters'
import { formatMs, statusLabel, statusTone, tokenCount, type Roster } from './display'
import EventItem from './EventItem.vue'
import type { TurnView } from './feed'

const props = defineProps<{
  turn: TurnView
  roster: Roster
  events: readonly LedgerEntry[]
  stream?: string
}>()
const emit = defineEmits<{ citation: [selection: CitationSelection]; open: [turnId: string] }>()

const expanded = ref(true)
const streamEl = ref<HTMLElement | null>(null)

const live = computed(() => props.turn.status === 'running')
const tokens = computed(() => tokenCount(props.turn.usage))
const modelMismatch = computed(
  () => props.turn.modelServed !== null && props.turn.modelRequested !== null && props.turn.modelServed !== props.turn.modelRequested,
)
const heading = computed(() => props.roster.label(props.turn.participantId) || props.turn.turnId)

// Keep the newest streamed text in view.
watch(
  () => props.stream,
  async () => {
    await nextTick()
    if (streamEl.value) streamEl.value.scrollTop = streamEl.value.scrollHeight
  },
)
</script>

<template>
  <article class="turn" :data-status="turn.status">
    <header class="head">
      <span class="pn-dot" :style="{ background: roster.color(turn.participantId) }" />
      <button type="button" class="who" :aria-expanded="expanded" @click="expanded = !expanded">{{ heading }}</button>
      <span class="meta">
        <template v-if="turn.phase === 'gate'">Your decision</template><template v-else>{{ turn.kind }}<template v-if="turn.phase"> · {{ turn.phase }}</template></template
        ><template v-if="turn.round"> · round {{ turn.round }}</template>
      </span>
      <span class="pn-badge" :data-tone="statusTone(turn.status)">{{ statusLabel(turn.status) }}</span>
      <span v-if="turn.attempts > 1" class="pn-badge" data-tone="warn">attempt {{ turn.attempts }}</span>
      <span class="facts">
        <span v-if="turn.modelServed ?? turn.modelRequested" :class="{ mismatch: modelMismatch }" :title="modelMismatch ? `Requested ${turn.modelRequested}` : ''">
          {{ turn.modelServed ?? turn.modelRequested }}
        </span>
        <span v-if="turn.latencyMs !== null">{{ formatMs(turn.latencyMs) }}</span>
        <span v-if="tokens !== null">{{ tokens }} tokens</span>
        <button type="button" class="link" @click="emit('open', turn.turnId)">Details</button>
      </span>
    </header>

    <template v-if="expanded">
      <pre v-if="live || stream" ref="streamEl" class="stream" aria-live="polite">{{ stream || 'Waiting for output.' }}<span v-if="live" class="caret" /></pre>
      <p v-if="turn.status === 'awaiting_human'" class="pn-muted">Waiting for a human response.</p>
      <p v-if="turn.status === 'interrupted' && !events.length" class="pn-muted">Cut off when the run stopped. Nothing from this turn reached the record.</p>
      <p v-if="turn.error" class="pn-error">{{ turn.error }}</p>
      <ul v-if="turn.violations.length > 0" class="violations">
        <li v-for="(v, i) in turn.violations" :key="i">{{ v }}</li>
      </ul>
      <div v-if="events.length > 0" class="events">
        <EventItem v-for="event in events" :key="event.eventId" :event="event" :roster="roster" @citation="emit('citation', $event)" />
      </div>
      <p v-else-if="turn.status === 'accepted'" class="pn-muted">No ledger events from this turn yet.</p>
    </template>
  </article>
</template>

<style scoped>
.turn {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-4);
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
}

.turn[data-status='running'] {
  border-color: color-mix(in srgb, var(--pn-accent) 50%, var(--pn-border));
}

.turn[data-status='failed'] {
  border-color: color-mix(in srgb, var(--pn-danger) 40%, var(--pn-border));
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.who {
  font: inherit;
  font-weight: 600;
  border: 0;
  padding: 0;
  background: none;
  cursor: pointer;
  color: var(--pn-text);
}

.meta {
  color: var(--pn-text-muted);
  font-size: 13px;
}

.facts {
  margin-left: auto;
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.mismatch {
  color: var(--pn-danger);
}

.link {
  font: inherit;
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-accent);
  cursor: pointer;
}

.stream {
  margin: 0;
  max-height: 240px;
  overflow: auto;
  padding: var(--pn-space-2) var(--pn-space-3);
  background: var(--pn-surface-muted);
  border-radius: var(--pn-radius);
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  white-space: pre-wrap;
  word-break: break-word;
}

.caret {
  display: inline-block;
  width: 6px;
  height: 1em;
  margin-left: 2px;
  vertical-align: text-bottom;
  background: var(--pn-accent);
  animation: blink 1s steps(2) infinite;
}

@keyframes blink {
  to {
    visibility: hidden;
  }
}

.violations {
  margin: 0;
  padding-left: var(--pn-space-5);
  color: var(--pn-warn);
  font-size: 13px;
}

.events {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}
</style>
