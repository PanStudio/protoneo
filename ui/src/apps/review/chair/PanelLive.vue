<script setup lang="ts">
// The panel as it works, for a narrow inspector: how far it is, one row per seat
// with its stances, the live words of whoever is speaking as a streaming
// exchange, then the newest entries: the panel's in pencil, yours in ink.
import { computed, nextTick, ref, watch } from 'vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import { formatValue, type Criterion, type LedgerEntry } from '../../../kernel/run/adapters'
import { modelWhere, roster } from '../../../kernel/run/display'
import { speakingNow } from '../../../kernel/run/speaking'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PExchange from '../../../kernel/ui/PExchange.vue'
import PWorking from '../../../kernel/ui/PWorking.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import KindMark from './KindMark.vue'
import { scoringSeats, seatStatus } from './model'

const props = defineProps<{ run: RunStore }>()
const emit = defineEmits<{ 'focus-event': [entry: LedgerEntry] }>()

const PAGE = 30
const WORDS = { speaking: 'Speaking', waiting: 'Waiting', done: 'Done' }

const people = computed(() => roster(props.run.participants))
const mine = (id: string) => !!people.value.human?.(id)
const seats = computed(() =>
  scoringSeats(props.run.participants).map((p) => ({
    id: p.participantId,
    status: seatStatus(p.participantId, props.run.steps, props.run.isTerminal),
  })),
)
const speaking = computed(() => {
  const now = speakingNow(props.run.steps, props.run.ledger)
  const running = now && props.run.feed.turns[now.turnId]?.status === 'running'
  return running ? now : null
})
const served = computed(() => (speaking.value ? (props.run.feed.turns[speaking.value.turnId]?.modelServed ?? null) : null))
const finished = computed(() => seats.value.filter((s) => s.status === 'done').length)
const state = computed(() => {
  if (props.run.isTerminal) return { label: 'The panel has finished', state: 'done' as const }
  if (props.run.runStatus === 'paused') return { label: 'The run is paused', state: 'queued' as const }
  if (speaking.value) return { label: `${people.value.short(speaking.value.participantId)} is speaking`, state: 'working' as const }
  return { label: 'Between steps', state: 'queued' as const }
})
const stream = computed(() => (speaking.value ? (props.run.feed.tokens[speaking.value.turnId] ?? '') : ''))
const shown = ref(PAGE)
const newest = computed(() => props.run.ledger.filter((e) => e.speaker !== 'system').reverse())
const entries = computed(() => newest.value.slice(0, shown.value))
const titles = computed(() => new Map(props.run.criteria.map((c) => [c.criterionId, c.title])))

function range(c: Criterion): { min: number; max: number } {
  const levels = c.scale.labels.length || c.scale.options.length
  return { min: c.scale.min ?? 1, max: c.scale.max ?? (levels || 5) }
}

function stance(seat: string, c: Criterion): number | string | boolean | null {
  const value = props.run.snapshot?.stances[seat]?.[c.criterionId]?.value
  return typeof value === 'number' || typeof value === 'string' || typeof value === 'boolean' ? value : null
}

function line(e: LedgerEntry): string {
  if (e.text) return e.text
  if (e.kind === 'stance' && e.criterionId) return `${titles.value.get(e.criterionId) ?? e.criterionId}: ${formatValue(e.value)}`
  return e.kind
}

// Keep the newest streamed text in view.
const pane = ref<HTMLElement | null>(null)
watch(stream, () => void nextTick(() => pane.value && (pane.value.scrollTop = pane.value.scrollHeight)))
</script>

<template>
  <div class="live">
    <PWorking :label="state.label" :state="state.state" :done="finished" :total="seats.length" />

    <ul :class="['seats pn-pencil', { 'is-working': !!speaking }]" aria-label="Panel seats">
      <li v-for="s in seats" :key="s.id" class="seat">
        <b class="pn-who" :style="{ '--who': people.color(s.id) }">{{ people.short(s.id) }}</b>
        <span :class="['st', s.status]"><i class="nib" aria-hidden="true" />{{ WORDS[s.status] }}</span>
        <span class="cells">
          <PScoreCell v-for="c in run.criteria" :key="c.criterionId" size="sm" :value="stance(s.id, c)" :min="range(c).min" :max="range(c).max" :title="`${people.short(s.id)} on ${c.title}`" />
        </span>
      </li>
    </ul>

    <section v-if="speaking" class="now" aria-label="Speaking now">
      <PExchange kind="Turn" state="streaming" :who="people.label(speaking.participantId)" :model="served" :where="modelWhere(served)" :lines="0" phase="Writing" dense>
        <pre ref="pane">{{ stream || 'Waiting for output.' }}</pre>
      </PExchange>
    </section>

    <p v-if="!entries.length" class="pn-faint">Entries appear here as the panel speaks.</p>
    <ol v-else class="entries" aria-label="Newest entries first">
      <li v-for="e in entries" :key="e.eventId">
        <button type="button" :class="['entry', mine(e.speaker) ? 'by-you' : 'by-machine']" @click="emit('focus-event', e)">
          <KindMark :kind="e.kind" :hollow="e.verification === 'unverified'" :color="people.color(e.speaker)" />
          <span class="body">
            <span class="meta">
              <span :class="['pn-sign', mine(e.speaker) ? 'pn-sign--ink' : 'pn-sign--pencil']" aria-hidden="true" />
              <b>{{ people.short(e.speaker) }}</b>
              <span class="kind">{{ e.kind }}</span>
              <VerifyMark :status="e.verification" />
            </span>
            <span class="text">{{ line(e) }}</span>
          </span>
        </button>
      </li>
    </ol>
    <PButton v-if="newest.length > shown" size="sm" variant="ghost" @click="shown += PAGE">Show older entries</PButton>
  </div>
</template>

<style scoped>
.live {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
  font-size: var(--pn-text-sm);
}

/* The seats as one card: a row a seat, its scores under its name. */
.seats {
  list-style: none;
  margin: 0;
  padding: 2px 0 2px var(--pn-edge);
}

.seat {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 6px 8px;
  align-items: center;
  padding: 10px var(--pn-space-3);
}

.seat + .seat {
  border-top: 1px solid var(--pn-pencil-line);
}

.seat b {
  overflow: hidden;
  text-overflow: ellipsis;
}

.st {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

/* The seat's nib: hollow while it waits, hatched while it writes, filled when done. */
.nib {
  width: 10px;
  height: 10px;
  border-radius: 2px;
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.st.speaking {
  color: var(--pn-pencil-text);
  font-weight: 550;
}

.st.speaking .nib {
  background: var(--pn-hatch-fine);
  background-size: 6px 6px;
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.st.done {
  color: var(--pn-text-muted);
}

.st.done .nib {
  background: var(--pn-graphite);
  box-shadow: none;
}

.cells {
  grid-column: 1 / -1;
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
}

pre {
  margin: 0;
  max-height: 9em;
  overflow-y: auto;
  font: 400 var(--pn-text-xs) / 1.45 var(--pn-font-mono);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.entries {
  list-style: none;
  margin: 0;
  padding: 0;
}

.entry {
  position: relative;
  display: flex;
  gap: 8px;
  width: 100%;
  min-height: var(--pn-control-height);
  padding: 10px 6px 10px 14px;
  border: 0;
  border-bottom: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}

/* The edge says whose it is: hatched for the panel, a solid ink rule for you. */
.entry::before {
  content: '';
  position: absolute;
  inset: 6px auto 6px 0;
  width: 3px;
  background: var(--pn-hatch-fine);
  background-size: 6px 6px;
}

.entry.by-you::before {
  background: var(--pn-ink);
}

.entry.by-machine .text {
  color: var(--pn-pencil-text);
}

.entry:hover {
  background: var(--pn-surface-muted);
}

.entry:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: -2px;
}

.body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 8px;
}

.meta b {
  font-weight: 550;
}

.kind {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.text {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  overflow: hidden;
  overflow-wrap: anywhere;
}
</style>
