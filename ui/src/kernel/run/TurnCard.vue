<script setup lang="ts">
// One turn as an exchange: the seat that wrote it, on which model, where it ran,
// what it cost, and what it added to the ledger, folded after a few lines. A
// person's turn is drawn as yours, not as a machine's slip. While a turn runs,
// its live token stream shows instead.
import { computed, nextTick, ref, watch } from 'vue'
import type { CitationSelection, LedgerEntry } from './adapters'
import { clockTime, formatMs, groupViolations, modelWhere, streamProse, tokenCount, turnFailure, turnTitle, type Roster } from './display'
import EventItem from './EventItem.vue'
import type { TurnView } from './feed'
import PExchange, { type ExchangeState } from '../ui/PExchange.vue'
import { formatTokens } from '../ui/status'

const props = defineProps<{
  turn: TurnView
  roster: Roster
  events: readonly LedgerEntry[]
  stream?: string
}>()
const emit = defineEmits<{ citation: [selection: CitationSelection]; open: [turnId: string] }>()

const streamEl = ref<HTMLElement | null>(null)
const live = computed(() => props.turn.status === 'running')
const human = computed(() => props.roster.human?.(props.turn.participantId) ?? false)
const tokens = computed(() => tokenCount(props.turn.usage))
const model = computed(() => props.turn.modelServed ?? props.turn.modelRequested)
const modelMismatch = computed(
  () => props.turn.modelServed !== null && props.turn.modelRequested !== null && props.turn.modelServed !== props.turn.modelRequested,
)
const who = computed(() => props.roster.label(props.turn.participantId) || props.turn.turnId)
const title = computed(() => (props.turn.phase === 'gate' ? 'Your decision' : turnTitle(props.turn.kind, props.turn.round)))
const cost = computed(() =>
  [tokens.value ? `${formatTokens(tokens.value)} tokens` : '', props.turn.latencyMs ? formatMs(props.turn.latencyMs) : ''].filter(Boolean).join(' · ') || null,
)
// The stream is the model's JSON; show what it has said, not the braces.
const failure = computed(() => (props.turn.error ? turnFailure(props.turn.error) : null))
const prose = computed(() => (props.stream ? streamProse(props.stream) : null))
const state = computed<ExchangeState>(() => (live.value ? 'streaming' : 'idle'))
const statuses = computed(() => {
  const all = props.events.flatMap((e) => e.citations.filter((c) => c.quote || c.spanId).map((c) => c.status))
  return all.length ? all : null
})
const failed = computed(() => props.turn.status === 'failed' || props.turn.status === 'rejected')
const STATE_NOTE: Record<string, string> = {
  awaiting_human: 'Waiting for an answer.',
  pending: 'Queued for its turn.',
}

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
  <article v-if="human" class="mine pn-yours" :data-status="turn.status" :aria-label="`${title} from ${who}`">
    <header class="mine-head">
      <span class="pn-sign pn-sign--ink" aria-hidden="true" />
      <b>{{ who }}</b>
      <span class="pn-faint">{{ title }}</span>
      <span v-if="turn.finishedAt" class="pn-faint pn-num">{{ clockTime(turn.finishedAt) }}</span>
      <button type="button" class="link" @click="emit('open', turn.turnId)">Details</button>
    </header>
    <p v-if="STATE_NOTE[turn.status]" class="pn-muted">{{ STATE_NOTE[turn.status] }}</p>
    <div v-if="events.length" class="events">
      <EventItem v-for="event in events" :key="event.eventId" :event="event" :roster="roster" @citation="emit('citation', $event)" />
    </div>
  </article>

  <PExchange
    v-else
    kind="Turn"
    :state="state"
    :who="who"
    :model="model"
    :where="modelWhere(model)"
    :cost="cost"
    :when="clockTime(turn.finishedAt) || null"
    :title="title"
    :statuses="statuses"
    :lines="10"
    :phase="live ? (stream ? 'Writing' : 'Thinking') : null"
    :data-status="turn.status"
    :class="{ failed }"
  >
    <template v-if="modelMismatch || turn.attempts > 1" #aside>
      <span v-if="modelMismatch" class="stamp mismatch" :title="`Requested ${turn.modelRequested}`">model swapped</span>
      <span v-if="turn.attempts > 1" class="stamp pn-num">attempt {{ turn.attempts }}</span>
    </template>
    <div v-if="prose?.length" ref="streamEl" class="stream prose" aria-busy="true">
      <p v-for="(said, i) in prose" :key="i">{{ said }}</p>
    </div>
    <template v-else-if="prose" />
    <pre v-else-if="stream" ref="streamEl" class="stream" aria-busy="true">{{ stream }}</pre>
    <p v-else-if="live && turn.waitingFor" class="pn-muted">Waiting for {{ turn.waitingFor }}.</p>
    <template v-else-if="live" />
    <div v-else-if="events.length" class="events">
      <EventItem v-for="event in events" :key="event.eventId" :event="event" :roster="roster" @citation="emit('citation', $event)" />
    </div>
    <p v-else-if="turn.status === 'interrupted'" class="pn-muted">Cut off when the run stopped. Nothing from this turn reached the record.</p>
    <p v-else-if="STATE_NOTE[turn.status]" class="pn-muted">{{ STATE_NOTE[turn.status] }}</p>
    <p v-else-if="turn.status === 'accepted'" class="pn-muted">Accepted, with nothing added to the record.</p>
    <template v-if="turn.error || turn.violations.length" #note>
      <template v-if="failure">
        <p class="pn-error">{{ failure.says }} <RouterLink v-if="failure.fix" :to="failure.fix.to" class="fix">{{ failure.fix.label }}</RouterLink></p>
        <details v-if="failure.detail" class="raw">
          <summary>What the system reported</summary>
          <code class="pn-mono">{{ failure.detail }}</code>
        </details>
      </template>
      <p v-else-if="failed && turn.violations.length" class="pn-error">
        {{ turn.attempts > 1 ? `Rejected after ${turn.attempts} attempts. The last one broke these ledger rules:` : 'Rejected. It broke these ledger rules:' }}
      </p>
      <ul v-if="turn.violations.length" class="violations">
        <li v-for="(v, i) in groupViolations(turn.violations)" :key="i">{{ v }}</li>
      </ul>
    </template>
    <template #actions>
      <button type="button" class="link" @click="emit('open', turn.turnId)">Details</button>
    </template>
  </PExchange>
</template>

<style scoped>
.mine {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4);
}

.mine-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.mine-head .link {
  margin-left: auto;
}

.link {
  font: inherit;
  font-size: var(--pn-text-sm);
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-text-muted);
  text-decoration: underline;
  text-decoration-color: var(--pn-border-strong);
  text-underline-offset: 3px;
  cursor: pointer;
}

.link:hover {
  color: var(--pn-text);
}

/* Stamps beside the provenance: small and on one line. */
.stamp {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
  white-space: nowrap;
}

.mismatch {
  color: var(--pn-danger);
}

.failed {
  box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--pn-danger) 40%, var(--pn-border));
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

.prose {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: 0;
  background: none;
  border-radius: 0;
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-sm);
  line-height: 1.55;
  white-space: normal;
}

.prose p {
  margin: 0;
  white-space: pre-line;
}

/* Inside the red sentence the ink link is not told apart by colour alone. */
.fix {
  margin-left: var(--pn-space-1);
  white-space: nowrap;
  text-decoration: underline;
  text-decoration-thickness: 1px;
  text-underline-offset: 3px;
}

.raw summary {
  cursor: pointer;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.raw code {
  display: block;
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
  color: var(--pn-text-muted);
}

.violations {
  margin: 0;
  padding-left: var(--pn-space-5);
  color: var(--pn-warn);
  font-size: var(--pn-text-sm);
}

.events {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}
</style>
