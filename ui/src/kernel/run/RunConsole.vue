<script setup lang="ts">
// Live console for one run. The route of steps runs down the side; the main
// column leads with the human's move (a checkpoint waiting on you, or steering
// a live panel), then who is speaking now, then every turn as an exchange.
// Positions and open disagreements sit to the right, the ledger underneath.
// Embeddable: it takes a run id, makes no route assumptions, and reports
// status changes and citation clicks as events.
import './run.css'
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../api/problem'
import { useRunStore, type RunAction, type RunStore } from '../stores/run'
import { hasClerk, type CitationSelection, type LedgerEntry } from './adapters'
import CruxList from './CruxList.vue'
import { humanTurnTitle, roster as makeRoster } from './display'
import HumanTurnPanel from './HumanTurnPanel.vue'
import InterventionBox from './InterventionBox.vue'
import LedgerTable from './LedgerTable.vue'
import RunHead from './RunHead.vue'
import StanceChart from './StanceChart.vue'
import Timeline from './Timeline.vue'
import EventCard from '../record/EventCard.vue'
import { provideRecord } from '../record/context'
import PEmpty from '../ui/PEmpty.vue'
import POwn from '../ui/POwn.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import { phaseName, phaseRanges, phasesAhead, speakingNow } from './speaking'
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
    /** The embedding page answers gate turns itself, so the console does not offer them. */
    gatesElsewhere?: boolean
    /** The console is the page: lead with its decision bar (one per page, so off when embedded). */
    decision?: boolean
    /** The page already flags the stop, so the console says why without a second alarm. */
    stopNoted?: boolean
  }>(),
  { live: true, controls: true, interventions: false, ledger: false, gatesElsewhere: false, decision: false, stopNoted: false },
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
  return { index: i + 1, total: s.value.steps.length, name: phases.value[i]?.label || phaseName(step) }
})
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

const waitingIds = computed(() => new Set(s.value.awaitingHuman.map((t) => t.turnId)))
const clerk = computed(() => hasClerk(s.value.participants))
const humanTurns = computed(() => s.value.awaitingHuman.filter((t) => !(props.gatesElsewhere && t.phase === 'gate')))
const ahead = computed(() => (s.value.runStatus === 'completed' ? [] : phasesAhead(s.value.steps, s.value.run?.protocolPhases ?? [])))
const steering = computed(() => props.interventions && !s.value.isTerminal)
const speaking = computed(() => (now.value && !waitingIds.value.has(now.value.turnId) ? now.value : null))
const hasMove = computed(() => humanTurns.value.length > 0 || steering.value || !!speaking.value)
function stepOf(turnId: string): string | null {
  const i = s.value.steps.findIndex((x) => x.turns.some((t) => t.turnId === turnId))
  return i < 0 ? null : `Step ${i + 1}`
}

const waiting = computed(() =>
  humanTurns.value.map((t) => ({ title: humanTurnTitle(t.kind, s.value.feed.humanTasks[t.turnId]?.label, people.value.label(t.participantId)), step: stepOf(t.turnId) })),
)
const moveEl = ref<HTMLElement | null>(null)
const recordEl = ref<HTMLElement | null>(null)

function go(to: 'answer' | 'record'): void {
  const el = to === 'answer' ? moveEl.value : (recordEl.value ?? null)
  if (!el) return
  el.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' })
  if (to === 'answer') el.querySelector<HTMLElement>('textarea, input')?.focus({ preventScroll: true })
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
    <!-- A run that never loaded shows only why, not an empty console that looks live. -->
    <PEmpty v-if="s.status === 'error' && !s.run" title="Could not load this run" tone="bad" :retry="() => s.load()">
      {{ s.error?.message }}
    </PEmpty>
    <!-- The run lands once, whole: nothing before its record (the page head is still settling),
         then a held shape until its ledger and the stream's replay are in. -->
    <div v-else-if="!s.landed" class="landing">
      <template v-if="s.run">
        <PSkeleton height="132px" />
        <PSkeleton :lines="7" />
      </template>
    </div>
    <template v-else>
      <RunHead :s="s" :live="live" :controls="controls" :phase-now="phaseNow" :decision="decision" :waiting="waiting" :quiet-stop="stopNoted" @action="act" @go="go" />

      <div :class="['grid', { 'no-move': !hasMove }]">
        <StepRail class="rail" :steps="s.steps" :roster="people" :ledger="s.ledger" :selected="detail.turnId" :ahead="ahead" :stopped="s.isTerminal" @open="openTurn" />

        <div v-if="hasMove" ref="moveEl" class="move">
          <HumanTurnPanel
            v-for="turn in humanTurns"
            :key="turn.turnId"
            :turn-id="turn.turnId"
            :who="people.label(turn.participantId)"
            :color="people.color(turn.participantId)"
            :kind="turn.kind"
            :task="s.feed.humanTasks[turn.turnId] ?? null"
            :clerk="clerk"
            :live="live"
            :step="stepOf(turn.turnId)"
            :send="(payload) => s.respond(turn.turnId, payload)"
          />
          <POwn v-if="speaking" by="panel" :label="people.label(speaking.participantId)" :meta="`${speaking.kind} · ${speaking.phase}`" class="now" aria-label="Speaking now">
            <p v-if="!speaking.addressed.length" class="pn-muted why">No open challenge is addressed to this seat; this is its scheduled turn.</p>
            <template v-else>
              <p class="pn-muted why">
                Answering <span class="pn-num">{{ speaking.addressed.length }}</span> open {{ speaking.addressed.length === 1 ? 'item' : 'items' }}:
              </p>
              <EventCard v-for="e in speaking.addressed.slice(0, 2)" :key="e.eventId" :entry="e" compact class="asked" />
            </template>
          </POwn>
          <InterventionBox
            v-if="steering"
            class="steer"
            :participants="s.participants"
            :ledger="s.ledger"
            :roster="people"
            :send="s.intervene"
            :enabled="interventions"
            :quiet="humanTurns.length > 0"
          />
        </div>

        <div class="main">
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
            :open-last="s.isTerminal"
            @citation="emit('citation', $event)"
            @open-turn="openTurn"
          />
        </div>

        <aside class="side pn-note" tabindex="0" aria-label="Positions and disagreements">
          <StanceChart :trajectories="s.trajectories" :roster="people" :max-seq="maxLedgerSeq" :phases="phases" />
          <CruxList
            :snapshot="s.snapshot"
            :criteria="s.criteria"
            :roster="people"
            :events-by-id="eventsById"
            :unavailable="s.snapshotError?.message ?? null"
            @select-event="selectEvent"
          />
        </aside>
      </div>

      <div v-if="ledger" ref="recordEl" class="record">
        <LedgerTable :entries="s.ledger" :roster="people" :criteria="s.criteria" :highlight="highlight" :ended="s.isTerminal" @citation="emit('citation', $event)" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.console {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  container-type: inline-size;
}

.landing {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
}

/* The route at the side, your move then the turns in the middle, positions to the right. */
.grid {
  display: grid;
  grid-template-columns: 208px minmax(0, 1fr) 300px;
  grid-template-areas:
    'rail move side'
    'rail main side';
  grid-template-rows: auto 1fr;
  gap: var(--pn-space-5) var(--pn-space-6);
  align-items: start;
}

.grid.no-move {
  grid-template-areas: 'rail main side';
  grid-template-rows: auto;
}

.rail {
  grid-area: rail;
}

.record,
.move {
  scroll-margin-top: calc(var(--pn-above, 0px) + 12px);
}

.move {
  grid-area: move;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.main {
  grid-area: main;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  min-width: 0;
}

.side {
  grid-area: side;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  min-width: 0;
}

.rail,
.side {
  position: sticky;
  top: calc(var(--pn-above, 0px) + 12px);
  max-height: calc(100vh - var(--pn-above, 0px) - 24px);
  overflow: auto;
}

.now {
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) calc(var(--pn-rule-own) + var(--pn-space-3));
  border-radius: var(--pn-radius-md);
  background: var(--pn-pencil-ground);
}

.why {
  font-size: var(--pn-text-sm);
}

.asked {
  margin-top: var(--pn-space-2);
  padding-left: var(--pn-space-3);
  border-left: 2px solid var(--pn-border);
}

/* Paper: one column, nothing live, nothing scrolled out of sight. */
@media print {
  .grid {
    display: block;
  }

  .rail,
  .side {
    position: static;
    max-height: none;
    overflow: visible;
    margin-bottom: var(--pn-space-5);
  }

  .move {
    display: none;
  }
}

@container (max-width: 1060px) {
  .grid {
    grid-template-columns: 220px minmax(0, 1fr);
    grid-template-areas:
      'rail move'
      'rail main'
      'side side';
  }

  .grid.no-move {
    grid-template-areas:
      'rail main'
      'side side';
  }

  .side {
    position: static;
    max-height: none;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(300px, 420px));
    justify-content: start;
    gap: var(--pn-space-5) var(--pn-space-6);
  }
}

/* Narrow: your move first, then the route, then the turns. */
@container (max-width: 720px) {
  .grid,
  .grid.no-move {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas:
      'move'
      'rail'
      'main'
      'side';
    grid-template-rows: auto;
  }

  .grid.no-move {
    grid-template-areas:
      'rail'
      'main'
      'side';
  }

  .rail {
    position: static;
    max-height: none;
  }

  .side {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
