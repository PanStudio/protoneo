<script setup lang="ts">
// Live console for one run: timeline with streaming turns, stance
// trajectories, open disagreements, the ledger, human turns and run controls.
// Embeddable: it takes a run id, makes no route assumptions, and reports
// status changes and citation clicks as events.
import './run.css'
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../api/problem'
import { useRunStore, type RunAction, type RunStore } from '../stores/run'
import type { CitationSelection, LedgerEntry } from './adapters'
import CruxList from './CruxList.vue'
import { formatTime, roster as makeRoster, statusLabel, statusTone } from './display'
import HumanTurnForm from './HumanTurnForm.vue'
import InterventionBox from './InterventionBox.vue'
import LedgerTable from './LedgerTable.vue'
import RunControls from './RunControls.vue'
import StanceChart from './StanceChart.vue'
import Timeline from './Timeline.vue'
import TurnDetailPanel from './TurnDetailPanel.vue'

const props = withDefaults(
  defineProps<{
    runId: string
    /** Subscribe to the live event stream. Off shows the stored record only. */
    live?: boolean
    /** Show start, pause, resume and cancel. */
    controls?: boolean
    /** Enable the intervention box. */
    interventions?: boolean
  }>(),
  { live: true, controls: true, interventions: false },
)
const emit = defineEmits<{
  status: [status: string]
  citation: [selection: CitationSelection]
  'open-turn': [turnId: string]
}>()

const s = shallowRef<RunStore>(useRunStore(props.runId))
s.value.attach(props.live)

watch(
  () => props.runId,
  (next) => {
    s.value.detach()
    s.value = useRunStore(next)
    s.value.attach(props.live)
  },
)
onBeforeUnmount(() => s.value.detach())

const people = computed(() => makeRoster(s.value.participants))
const eventsById = computed(() => Object.fromEntries(s.value.ledger.map((e) => [e.eventId, e])))
const eventsByTurn = computed(() => {
  const byTurn: Record<string, LedgerEntry[]> = {}
  for (const e of s.value.ledger) if (e.turnId) (byTurn[e.turnId] ??= []).push(e)
  return byTurn
})
const maxLedgerSeq = computed(() => s.value.ledger[s.value.ledger.length - 1]?.seq ?? 0)
const highlight = ref<string | null>(null)

watch(
  () => s.value.runStatus,
  (status) => {
    if (status) emit('status', status)
  },
)

// Turn details panel.
const detail = reactive({ turnId: null as string | null, loading: false, error: null as string | null })

async function openTurn(turnId: string): Promise<void> {
  emit('open-turn', turnId)
  Object.assign(detail, { turnId, loading: true, error: null })
  try {
    await s.value.loadTurn(turnId)
  } catch (cause) {
    detail.error = cause instanceof ApiError ? cause.message : String(cause)
  } finally {
    detail.loading = false
  }
}

// Human turns: load each awaiting turn's contract, then submit the response.
const human = reactive<Record<string, { submitting: boolean; error: string | null; loadError: string | null }>>({})

watch(
  () => s.value.awaitingHuman.map((t) => t.turnId),
  (ids) => {
    for (const turnId of ids) {
      if (human[turnId]) continue
      human[turnId] = { submitting: false, error: null, loadError: null }
      s.value.loadTurn(turnId).catch((cause: unknown) => {
        human[turnId]!.loadError = cause instanceof ApiError ? cause.message : String(cause)
      })
    }
  },
  { immediate: true },
)

async function respond(turnId: string, payload: Record<string, unknown>): Promise<void> {
  const state = human[turnId]!
  state.submitting = true
  state.error = null
  try {
    await s.value.respond(turnId, payload)
  } catch (cause) {
    state.error = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    state.submitting = false
  }
}

function act(action: RunAction): void {
  void s.value.control(action)
}

function selectEvent(eventId: string): void {
  highlight.value = null
  queueMicrotask(() => (highlight.value = eventId))
}
</script>

<template>
  <div class="console">
    <p v-if="s.status === 'error' && !s.run" class="pn-error">Could not load run {{ runId }}: {{ s.error?.message }}</p>

    <header class="head">
      <div class="title">
        <h1>Run <code>{{ runId }}</code></h1>
        <span v-if="s.runStatus" class="pn-badge" :data-tone="statusTone(s.runStatus)">{{ statusLabel(s.runStatus) }}</span>
        <span v-if="live && !s.isTerminal" class="conn" :data-state="s.connection">{{ s.connection === 'open' ? 'live' : s.connection }}</span>
      </div>
      <RunControls v-if="controls" :status="s.runStatus" :pending="s.pendingAction" @action="act" />
    </header>
    <p v-if="s.run" class="facts pn-muted">
      <span v-if="s.run.app">{{ s.run.app }}</span>
      <span>{{ s.participants.length }} participants</span>
      <span>{{ s.criteria.length }} criteria</span>
      <span v-if="s.run.startedAt">started {{ formatTime(s.run.startedAt) }}</span>
      <span v-if="s.feed.stopReason ?? s.run.stopReason">stopped: {{ s.feed.stopReason ?? s.run.stopReason }}</span>
      <span v-if="s.feed.stopDetail">{{ s.feed.stopDetail }}</span>
    </p>
    <p v-if="s.run?.error" class="pn-error">{{ s.run.error }}</p>
    <p v-if="s.actionError" class="pn-error" role="alert">{{ s.actionError.message }}</p>

    <section v-for="turn in s.awaitingHuman" :key="turn.turnId" class="pn-panel human">
      <h2>{{ people.label(turn.participantId) }} is up: {{ turn.kind }}</h2>
      <p v-if="human[turn.turnId]?.loadError" class="pn-error">{{ human[turn.turnId]!.loadError }}</p>
      <HumanTurnForm
        v-else-if="s.turnDetails[turn.turnId]?.responseSchema"
        :schema="s.turnDetails[turn.turnId]!.responseSchema!"
        :submitting="human[turn.turnId]?.submitting"
        :error="human[turn.turnId]?.error"
        @submit="respond(turn.turnId, $event)"
      />
      <p v-else-if="s.turnDetails[turn.turnId]" class="pn-muted">This turn has no response contract to fill in.</p>
      <p v-else class="pn-muted">Loading the response form.</p>
    </section>

    <div class="grid">
      <Timeline
        class="main"
        :steps="s.steps"
        :roster="people"
        :events-by-turn="eventsByTurn"
        :tokens="s.feed.tokens"
        @citation="emit('citation', $event)"
        @open-turn="openTurn"
      />
      <aside class="side">
        <TurnDetailPanel
          v-if="detail.turnId"
          :detail="s.turnDetails[detail.turnId] ?? null"
          :roster="people"
          :loading="detail.loading"
          :error="detail.error"
          @close="detail.turnId = null"
        />
        <StanceChart :trajectories="s.trajectories" :roster="people" :max-seq="maxLedgerSeq" />
        <CruxList
          :snapshot="s.snapshot"
          :criteria="s.criteria"
          :roster="people"
          :events-by-id="eventsById"
          :unavailable="s.snapshotError?.message ?? null"
          @select-event="selectEvent"
        />
        <InterventionBox
          v-if="interventions && !s.isTerminal"
          :participants="s.participants"
          :send="s.intervene"
          :enabled="interventions"
        />
      </aside>
    </div>

    <LedgerTable :entries="s.ledger" :roster="people" :criteria="s.criteria" :highlight="highlight" @citation="emit('citation', $event)" />
  </div>
</template>

<style scoped>
.console {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
}

.title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

h1 {
  font-size: 18px;
}

.conn {
  font-size: 12px;
  color: var(--pn-text-faint);
}

.conn[data-state='open'] {
  color: var(--pn-ok);
}

.conn[data-state='reconnecting'],
.conn[data-state='unauthorized'] {
  color: var(--pn-warn);
}

.facts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  font-size: 13px;
}

.human {
  border-color: color-mix(in srgb, var(--pn-warn) 45%, var(--pn-border));
}

.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(280px, 380px);
  gap: var(--pn-space-4);
  align-items: start;
}

.side {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  position: sticky;
  top: calc(var(--pn-topbar-height) + var(--pn-space-3));
  max-height: calc(100vh - var(--pn-topbar-height) - var(--pn-space-5));
  overflow: auto;
}

@media (max-width: 900px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .side {
    position: static;
    max-height: none;
  }
}
</style>
