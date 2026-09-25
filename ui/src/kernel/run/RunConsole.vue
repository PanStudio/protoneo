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
import { roster as makeRoster, stopReasonText } from './display'
import HumanTurnForm from './HumanTurnForm.vue'
import InterventionBox from './InterventionBox.vue'
import LedgerTable from './LedgerTable.vue'
import RunControls from './RunControls.vue'
import StanceChart from './StanceChart.vue'
import Timeline from './Timeline.vue'
import EventCard from '../record/EventCard.vue'
import { provideRecord } from '../record/context'
import PStatus from '../ui/PStatus.vue'
import { formatDuration, formatTokens } from '../ui/status'
import { phaseRanges, speakingNow } from './speaking'
import StepRail from './StepRail.vue'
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
    /** Show the full ledger table under the console. */
    ledger?: boolean
  }>(),
  { live: true, controls: true, interventions: false, ledger: false },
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
const now = computed(() => speakingNow(s.value.steps, s.value.ledger))
const phases = computed(() => phaseRanges(s.value.steps, eventsByTurn.value, maxLedgerSeq.value))
const phaseNow = computed(() => {
  const step = [...s.value.steps].reverse().find((x) => x.status === 'running') ?? null
  if (!step) return null
  const i = s.value.steps.indexOf(step)
  return { index: i + 1, total: s.value.steps.length, name: phases.value[i]?.label ?? '' }
})
const usage = computed(() => s.value.run?.usage ?? {})
const tokens = computed(() => Number(usage.value.total_tokens))
const wall = computed(() => Number(usage.value.wall_seconds))

provideRecord({
  event: (id) => eventsById.value[id] ?? null,
  get roster() {
    return people.value
  },
  openCitation: (citation) => emit('citation', { eventId: citation.eventId ?? '', citation }),
})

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

    <header class="strip">
      <PStatus :status="s.runStatus" />
      <span v-if="phaseNow" class="phase">{{ phaseNow.name }} · step {{ phaseNow.index }} of {{ phaseNow.total }}</span>
      <span v-if="Number.isFinite(wall) && wall > 0" class="pn-mono pn-faint">{{ formatDuration(wall) }}</span>
      <span v-if="Number.isFinite(tokens) && tokens > 0" class="pn-mono pn-faint">{{ formatTokens(tokens) }} tokens</span>
      <span v-if="live && !s.isTerminal" class="conn" :data-state="s.connection">{{ s.connection === 'open' ? 'Live' : s.connection }}</span>
      <span v-if="s.isTerminal && (s.feed.stopReason ?? s.run?.stopReason)" class="pn-faint">{{ stopReasonText(s.feed.stopReason ?? s.run?.stopReason) }}</span>
      <span class="grow" />
      <RunControls v-if="controls" :status="s.runStatus" :pending="s.pendingAction" @action="act" />
    </header>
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
      <StepRail class="rail" :steps="s.steps" :roster="people" :ledger="s.ledger" :selected="detail.turnId" @open="openTurn" />
      <div class="main">
        <section v-if="now" class="now" aria-label="Speaking now">
          <div class="who">
            <span class="dot" :style="{ background: people.color(now.participantId) }" />
            <b :style="{ color: people.color(now.participantId) }">{{ people.label(now.participantId) }}</b>
            <span class="pn-faint">{{ now.kind }} · {{ now.phase }}</span>
          </div>
          <p v-if="!now.addressed.length" class="pn-muted why">No open challenge is addressed to this panelist; this is their scheduled turn.</p>
          <template v-else>
            <p class="pn-muted why">Answering {{ now.addressed.length }} open {{ now.addressed.length === 1 ? 'item' : 'items' }} addressed to them:</p>
            <EventCard v-for="e in now.addressed.slice(0, 2)" :key="e.eventId" :entry="e" compact class="asked" />
          </template>
        </section>
        <TurnDetailPanel
          v-if="detail.turnId"
          :detail="s.turnDetails[detail.turnId] ?? null"
          :roster="people"
          :loading="detail.loading"
          :error="detail.error"
          @close="detail.turnId = null"
        />
        <Timeline
          :steps="s.steps"
          :roster="people"
          :events-by-turn="eventsByTurn"
          :tokens="s.feed.tokens"
          @citation="emit('citation', $event)"
          @open-turn="openTurn"
        />
      </div>
      <aside class="side">
        <StanceChart :trajectories="s.trajectories" :roster="people" :max-seq="maxLedgerSeq" :phases="phases" />
        <CruxList
          :snapshot="s.snapshot"
          :criteria="s.criteria"
          :roster="people"
          :events-by-id="eventsById"
          :unavailable="s.snapshotError?.message ?? null"
          @select-event="selectEvent"
        />
        <InterventionBox
          v-if="!s.isTerminal"
          :participants="s.participants"
          :send="s.intervene"
          :enabled="interventions"
        />
      </aside>
    </div>

    <LedgerTable v-if="ledger" :entries="s.ledger" :roster="people" :criteria="s.criteria" :highlight="highlight" @citation="emit('citation', $event)" />
  </div>
</template>

<style scoped>
.console {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.phase {
  font-weight: 600;
  text-transform: capitalize;
}

.grow {
  flex: 1;
}

.conn {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.conn[data-state='open'] {
  color: var(--pn-ok);
}

.conn[data-state='reconnecting'],
.conn[data-state='unauthorized'] {
  color: var(--pn-warn);
}

.human {
  border-color: var(--pn-warn);
}

.grid {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr) 360px;
  gap: 28px;
  align-items: start;
}

.rail,
.side {
  position: sticky;
  top: 12px;
  max-height: calc(100vh - 24px);
  overflow: auto;
}

.main {
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-width: 0;
}

.side {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.now {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 18px 20px;
  border: 1px solid var(--pn-accent);
  background: var(--pn-surface);
}

.now .who {
  display: flex;
  align-items: center;
  gap: 8px;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.why {
  font-size: var(--pn-text-sm);
}

.asked {
  padding-left: 12px;
  border-left: 2px solid var(--pn-border);
}

@media (max-width: 1200px) {
  .grid {
    grid-template-columns: 240px minmax(0, 1fr);
  }

  .side {
    grid-column: 1 / -1;
    position: static;
    max-height: none;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  }
}

@media (max-width: 760px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .rail {
    position: static;
    max-height: none;
  }
}
</style>
