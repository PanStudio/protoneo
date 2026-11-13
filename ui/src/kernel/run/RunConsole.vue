<script setup lang="ts">
// Live console for one run: timeline with streaming turns, stance
// trajectories, open disagreements, the ledger, human turns and run controls.
// Embeddable: it takes a run id, makes no route assumptions, and reports
// status changes and citation clicks as events.
import './run.css'
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../api/problem'
import { useRunStore, type RunAction, type RunStore } from '../stores/run'
import { hasClerk, type CitationSelection, type LedgerEntry } from './adapters'
import CruxList from './CruxList.vue'
import { roster as makeRoster, runWords, stopReasonText } from './display'
import HumanTurnPanel from './HumanTurnPanel.vue'
import InterventionBox from './InterventionBox.vue'
import LedgerTable from './LedgerTable.vue'
import RunControls from './RunControls.vue'
import StanceChart from './StanceChart.vue'
import Timeline from './Timeline.vue'
import EventCard from '../record/EventCard.vue'
import { provideRecord } from '../record/context'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import POwn from '../ui/POwn.vue'
import PStatus from '../ui/PStatus.vue'
import { formatDuration, formatTokens } from '../ui/status'
import { phaseName, phaseRanges, speakingNow } from './speaking'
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
  }>(),
  { live: true, controls: true, interventions: false, ledger: false, gatesElsewhere: false },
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
const completedNote = computed(() => {
  if (s.value.runStatus !== 'completed') return ''
  const raw = s.value.feed.stopReason ?? s.value.run?.stopReason
  return raw ? stopReasonText(raw).replace(/^Completed\.\s*/, '').trim() : ''
})
// The stream's state in words: anything but "Live" means the page may be behind.
const CONNECTION_WORDS: Record<string, string> = {
  open: 'Live',
  connecting: 'Connecting…',
  reconnecting: 'Reconnecting · showing what arrived',
  closed: 'Not live · showing what arrived',
  unauthorized: 'Signed out · sign in to follow',
}
const words = computed(() => runWords(s.value.runStatus, s.value.run?.error, s.value.feed.stopReason ?? s.value.run?.stopReason))
/** Where a stopped run was when it stopped: "step 2, moderated debate". */
const stoppedAt = computed(() => {
  const i = s.value.steps.findIndex((x) => x.status === 'interrupted' || x.status === 'failed')
  return i < 0 ? '' : ` in step ${i + 1}, ${phaseName(s.value.steps[i]!)}`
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
    <PEmpty v-if="s.status === 'error' && !s.run" title="Could not load this run" tone="bad">
      {{ s.error?.message }}
      <template #actions><PButton size="sm" icon="refresh" @click="s.load()">Try again</PButton></template>
    </PEmpty>
    <template v-else>
      <header class="strip">
        <PStatus :status="s.runStatus" :label="!s.runStatus && !s.run ? 'Loading run…' : words.label" />
        <span v-if="phaseNow" class="phase pn-num">{{ phaseNow.name }} · step {{ phaseNow.index }} of {{ phaseNow.total }}</span>
        <span v-if="Number.isFinite(wall) && wall > 0" class="pn-mono pn-faint pn-num">{{ formatDuration(wall) }}</span>
        <span v-if="Number.isFinite(tokens) && tokens > 0" class="pn-mono pn-faint pn-num">{{ formatTokens(tokens) }} tokens</span>
        <span v-if="live && !s.isTerminal" class="conn" :data-state="s.connection">{{ CONNECTION_WORDS[s.connection] ?? s.connection }}</span>
        <span v-if="completedNote" class="pn-faint">{{ completedNote }}</span>
        <span class="grow" />
        <RunControls v-if="controls" :status="s.runStatus" :pending="s.pendingAction" @action="act" />
      </header>
      <PEmpty v-if="s.run?.error" class="stopnote" :title="words.sentence ?? `The run stopped on an error${stoppedAt}`" tone="bad">
        Everything recorded before it is kept below.
        <code class="pn-mono raw">{{ s.run.error }}</code>
      </PEmpty>
      <PEmpty v-if="s.actionError" title="Action failed" tone="bad">{{ s.actionError.message }}</PEmpty>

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
        :send="(payload) => s.respond(turn.turnId, payload)"
      />

      <div class="grid">
        <StepRail class="rail" :steps="s.steps" :roster="people" :ledger="s.ledger" :selected="detail.turnId" @open="openTurn" />
        <div class="main">
          <POwn
            v-if="now && !waitingIds.has(now.turnId)"
            by="panel"
            :label="people.label(now.participantId)"
            :meta="`${now.kind} · ${now.phase}`"
            class="now"
            aria-label="Speaking now"
          >
            <p v-if="!now.addressed.length" class="pn-muted why">No open challenge is addressed to this seat; this is its scheduled turn.</p>
            <template v-else>
              <p class="pn-muted why">Answering <span class="pn-num">{{ now.addressed.length }}</span> open {{ now.addressed.length === 1 ? 'item' : 'items' }}:</p>
              <EventCard v-for="e in now.addressed.slice(0, 2)" :key="e.eventId" :entry="e" compact class="asked" />
            </template>
          </POwn>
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
        <aside class="side" tabindex="0" aria-label="Positions and disagreements">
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
            :ledger="s.ledger"
            :roster="people"
            :send="s.intervene"
            :enabled="interventions"
          />
        </aside>
      </div>

      <LedgerTable v-if="ledger" :entries="s.ledger" :roster="people" :criteria="s.criteria" :highlight="highlight" :ended="s.isTerminal" @citation="emit('citation', $event)" />
    </template>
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
}

.stopnote {
  max-width: 960px;
}

.raw {
  display: block;
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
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
.conn[data-state='closed'],
.conn[data-state='unauthorized'] {
  color: var(--pn-warn);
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
  top: calc(var(--pn-above, 0px) + 12px);
  max-height: calc(100vh - var(--pn-above, 0px) - 24px);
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
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) calc(var(--pn-rule-own) + var(--pn-space-3));
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.why {
  font-size: var(--pn-text-sm);
}

.asked {
  margin-top: var(--pn-space-2);
  padding-left: var(--pn-space-3);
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
