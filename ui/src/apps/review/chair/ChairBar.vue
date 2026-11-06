<script setup lang="ts">
// The chair's place in a review, under the tabs on every tab: the phases of the
// run, the gate that is holding it, and what panelists have asked. Everything is
// read back from REST and the replayed stream, so a reload lands on the same gate.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import { roster } from '../../../kernel/run/display'
import { speakingNow } from '../../../kernel/run/speaking'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import ChairComposer from './ChairComposer.vue'
import ChairRail from './ChairRail.vue'
import { chairOpenItems, chairSeat, gateAction, phaseRail, questionsForChair, reportState } from './model'

const props = defineProps<{ run: RunStore }>()

// The socket normally keeps this fresh. Without it, REST still has to surface a new gate.
const POLL_MS = 5000

const answered = ref<string[]>([])
const note = ref('')
const sending = ref(false)
const failure = ref<string | null>(null)
const taskFailure = ref<string | null>(null)
const listOpen = ref(false)
const more = ref(false)
const noteOpen = ref(false)
const answering = ref<string | null>(null)
const lastAnswer = shallowRef<{ event: LedgerEntry; atGate: boolean } | null>(null)

const chair = computed(() => chairSeat(props.run.participants))
const people = computed(() => roster(props.run.participants))
const stops = computed(() => phaseRail(props.run.run?.protocolPhases ?? [], props.run.steps, props.run.runStatus, reportState(Object.values(props.run.feed.reports))))
const gate = computed(() => props.run.awaitingHuman.find((t) => t.phase === 'gate' && t.participantId === chair.value?.participantId && !answered.value.includes(t.turnId)) ?? null)
const task = computed(() => (gate.value ? (props.run.turnDetails[gate.value.turnId]?.task ?? null) : null))
const myItems = computed(() => (chair.value ? chairOpenItems(props.run.snapshot, props.run.ledger, chair.value.participantId) : []))
const questions = computed(() => (chair.value ? questionsForChair(props.run.snapshot, props.run.ledger, chair.value.participantId) : []))
const gatePath = computed(() => props.run.steps.find((s) => s.stepIndex === gate.value?.stepIndex)?.protocolPath || null)
const action = computed(() => gateAction(props.run.run?.protocolPhases ?? [], gatePath.value, myItems.value.length))
const speaking = computed(() => speakingNow(props.run.steps, props.run.ledger))
const live = computed(() => !!chair.value && !props.run.isTerminal)
const disputes = computed(() => props.run.snapshot?.cruxes.length ?? 0)

function count(n: number, one: string, many: string): string {
  return n === 1 ? `1 ${one}` : `${n} ${many}`
}

const itemsLine = computed(() => {
  const n = myItems.value.length
  if (gate.value) return n ? `${count(n, 'of your items goes', 'of your items go')} to the panel.` : 'None of your items are open.'
  return n ? `${count(n, 'of your items is', 'of your items are')} open.` : 'None of your items are open.'
})
// Panelists assess side by side, so the latest step can have several turns running.
const working = computed(() => {
  for (let i = props.run.steps.length - 1; i >= 0; i--) {
    const ids = props.run.steps[i]!.turns.filter((t) => t.status === 'running' && t.participantId !== chair.value?.participantId).map((t) => t.participantId)
    if (ids.length) return ids
  }
  return []
})
const workLine = computed(() => {
  if (props.run.runStatus === 'paused') return 'The run is paused.'
  const names = working.value.map((id) => people.value.short(id))
  if (names.length > 1) return `${names.slice(0, -1).join(', ')} and ${names.at(-1)} are working.`
  const now = speaking.value
  return now && now.participantId !== chair.value?.participantId ? `${people.value.label(now.participantId)} is speaking.` : 'The panel is working.'
})

// The gate's words come from the server. A turn with no task has been answered by now.
async function loadTask(turnId: string): Promise<void> {
  taskFailure.value = null
  try {
    const detail = await props.run.loadTurn(turnId)
    if (!detail.task) answered.value = [...answered.value, turnId]
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    taskFailure.value = cause.detail ?? cause.message
  }
}

watch(
  () => gate.value?.turnId,
  (turnId) => {
    if (turnId) void loadTask(turnId)
  },
  { immediate: true },
)

async function proceed(): Promise<void> {
  const turn = gate.value
  if (!turn || sending.value) return
  sending.value = true
  failure.value = null
  const text = note.value.trim()
  const events = text ? [{ local_id: 'n1', kind: 'note', targets: [], addressed_to: [], criterion_id: null, text, value: null, confidence: null, citations: [], tags: [], ext: { outcome: null, agenda: null } }] : []
  try {
    await props.run.respond(turn.turnId, { output: { events } })
    answered.value = [...answered.value, turn.turnId]
    note.value = ''
    noteOpen.value = false
    more.value = false
    answering.value = null
    lastAnswer.value = null
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    if (cause.status === 409) answered.value = [...answered.value, turn.turnId]
    failure.value = cause.status === 409 ? 'This gate has already been answered.' : (cause.detail ?? cause.message)
  } finally {
    sending.value = false
  }
}

function onAnswered(event: LedgerEntry): void {
  lastAnswer.value = { event, atGate: !!gate.value }
  answering.value = null
}

const timer = setInterval(() => {
  if (!live.value || props.run.connection === 'open') return
  void props.run.refreshTurns()
  void props.run.refreshLedger()
}, POLL_MS)
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section v-if="chair" class="bar" :class="{ held: gate }" aria-label="Chair">
    <div class="top">
      <ChairRail :stops="stops" />
      <div v-if="gate" class="go">
        <PButton v-if="!noteOpen" variant="ghost" size="sm" icon="edit" :disabled="sending" @click="noteOpen = true">Add a note</PButton>
        <PButton variant="primary" size="sm" icon-right="right" :loading="sending" @click="proceed">{{ action.label }}</PButton>
      </div>
      <div v-else-if="live" class="work" role="status">
        <PStatus :status="run.runStatus === 'paused' ? 'paused' : 'running'" :label="workLine" />
        <span class="line">{{ itemsLine }}</span>
      </div>
    </div>

    <div v-if="gate" class="gate" role="status">
      <div class="heading">
        <PStatus status="awaiting_human" />
        <h2 v-if="task">{{ task.label }}</h2>
        <span class="line">{{ itemsLine }}</span>
        <span v-if="disputes" class="line signal">{{ disputes === 1 ? '1 open disagreement' : `${disputes} open disagreements` }}</span>
      </div>
      <button v-if="task" type="button" class="words" :class="{ open: more }" :aria-expanded="more" :title="more ? undefined : task.instructions" @click="more = !more">
        {{ task.instructions }}
      </button>
      <p v-else-if="taskFailure" class="bad">Could not load this gate: {{ taskFailure }}</p>
      <label v-if="noteOpen" class="note">
        <span>Note to the panel</span>
        <textarea v-model="note" class="pn-input" rows="2" :disabled="sending" />
      </label>
      <p v-if="failure" class="bad" role="alert">{{ failure }}</p>
    </div>

    <div v-if="live && questions.length" class="asked">
      <button type="button" class="toggle" :aria-expanded="listOpen" @click="listOpen = !listOpen">
        <PIcon :name="listOpen ? 'down' : 'right'" :size="14" />
        {{ questions.length === 1 ? '1 panelist question is waiting for you' : `${questions.length} panelist questions are waiting for you` }}
        <span class="pn-faint">Optional</span>
      </button>
      <ul v-if="listOpen" class="questions">
        <li v-for="q in questions" :key="q.eventId">
          <p><b :style="{ color: people.color(q.speaker) }">{{ people.short(q.speaker) }}</b> {{ q.text }} <VerifyMark :status="q.verification" /></p>
          <ChairComposer v-if="answering === q.eventId" :run="run" :passage="null" :target="q" kind="answer" @sent="onAnswered" @cancel="answering = null" />
          <PButton v-else size="sm" @click="answering = q.eventId">Answer</PButton>
        </li>
      </ul>
    </div>
    <p v-if="live && lastAnswer" class="line" role="status">
      Your answer is in the record. {{ lastAnswer.atGate ? 'It goes to the panel when you continue.' : 'The panel sees it on its next step.' }}
    </p>
  </section>
</template>

<style scoped>
/* The paper needs the height, so a gate is two lines until the chair asks for more. */
.bar {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: var(--pn-space-1) var(--pn-space-6);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface);
  font-size: var(--pn-text-sm);
}

.bar.held {
  border-bottom: 2px solid var(--pn-warn);
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px var(--pn-space-4);
  min-height: 36px;
}

.go {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.gate {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.heading {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
}

h2 {
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.line {
  font-weight: 500;
}

.signal {
  color: var(--pn-signal);
}

.words {
  display: block;
  width: 100%;
  overflow: hidden;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: inherit;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.words.open {
  max-width: var(--pn-reading-measure);
  white-space: normal;
}

.words:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.note {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: var(--pn-reading-measure);
  padding-top: var(--pn-space-1);
}

.note textarea {
  min-height: 64px;
  font-size: var(--pn-text-sm);
}

.bad {
  color: var(--pn-danger);
  overflow-wrap: anywhere;
}

.work {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px var(--pn-space-3);
}

.work :deep(.pn-status) {
  white-space: normal;
}

.toggle {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  min-height: 28px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
}

.toggle:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.toggle .pn-faint {
  font-weight: 400;
}

.questions {
  list-style: none;
  margin: 0;
  padding: 0;
  max-width: 860px;
}

.questions li {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-1);
  padding: var(--pn-space-2) 0;
  border-top: 1px solid var(--pn-border);
}

.questions li > p {
  overflow-wrap: anywhere;
}

.questions li > :deep(.composer) {
  width: 100%;
}

@media (max-width: 700px) {
  .bar {
    padding-inline: var(--pn-space-4);
  }
}
</style>
