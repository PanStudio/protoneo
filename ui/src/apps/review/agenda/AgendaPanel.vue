<script setup lang="ts">
// The chair's decision at the gate: what the panel prepared, which of it the debate
// argues, and what the debate can still answer. Sending or skipping passes the gate.
import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { roster } from '../../../kernel/run/display'
import { useKernelServices } from '../../../kernel/services'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import type { Job } from '../api'
import { chairOpenItems, chairSeat, panelSeats } from '../chair/model'
import AddedQuestions, { type AddedQuestion } from './AddedQuestions.vue'
import AgendaRow from './AgendaRow.vue'
import { contestedScores, debateRoundsLeft, groupByKind, protocolPhases, type AgendaView, type ContinueRequest, type ProtocolPhase } from './model'

const props = defineProps<{ job: Job; run: RunStore }>()
const emit = defineEmits<{ done: [] }>()
const { api } = useKernelServices()
const path = computed(() => ({ path: { job_id: props.job.jobId } }))

const view = shallowRef<AgendaView | null>(null)
const phases = shallowRef<ProtocolPhase[]>([])
const loadFailure = ref<string | null>(null)
const picks = reactive(new Set<string>())
const notes = reactive<Record<string, string>>({})
const added = ref<AddedQuestion[]>([])
const sending = ref<'send' | 'skip' | null>(null)
const failure = ref<string | null>(null)

const people = computed(() => roster(props.run.participants))
const seats = computed(() => panelSeats(props.run.participants))
const groups = computed(() => groupByKind(view.value?.items ?? []))
const sent = computed(() => (view.value?.items ?? []).filter((i) => i.selected))
const kept = computed(() => (view.value?.items ?? []).filter((i) => !i.selected))
// A run without a chair never holds a gate, so nobody set its agenda.
const chaired = computed(() => Object.values(props.run.feed.turns).some((t) => t.phase === 'gate'))
const gateTurn = computed(() => props.run.awaitingHuman.find((t) => t.phase === 'gate')?.turnId ?? null)
const roundsLeft = computed(() => debateRoundsLeft(phases.value, props.run.steps))
const addedOut = computed(() => added.value.filter((q) => q.text.trim()))
const count = computed(() => picks.size + addedOut.value.length)
const canAnswer = computed(() => (roundsLeft.value ?? 0) > 0)
const earlierItems = computed(() => {
  const chair = chairSeat(props.run.participants)
  return chair ? chairOpenItems(props.run.snapshot, props.run.ledger, chair.participantId).length : 0
})
const boundLine = computed(() => {
  const n = roundsLeft.value
  if (n === null || n === 0) return 'The debate has no rounds left, so new items would go unanswered. Skip the debate to continue.'
  return `At most ${n === 1 ? '1 debate round' : `${n} debate rounds`} can answer these. The debate ends once every item is answered.`
})
const earlierLine = computed(() => {
  const n = earlierItems.value
  if (!n) return null
  return n === 1 ? 'The item you already put to the panel still goes to it, even if you skip.' : `The ${n} items you already put to the panel still go to it, even if you skip.`
})

async function load(): Promise<void> {
  loadFailure.value = null
  try {
    const [agenda, runBody] = await Promise.all([
      api.get('/api/v1/apps/review/jobs/{job_id}/agenda', path.value),
      api.get('/api/v1/runs/{id}', { path: { id: props.job.runId } }),
    ])
    view.value = agenda
    phases.value = protocolPhases(runBody)
    picks.clear()
    for (const item of agenda.items) if (item.selected) picks.add(item.item_id)
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    loadFailure.value = cause.detail ?? cause.message
  }
}

// A new gate is a new agenda; the same gate keeps what the chair has picked.
watch(gateTurn, () => void load(), { immediate: true })

function toggle(itemId: string, on: boolean): void {
  if (on) picks.add(itemId)
  else picks.delete(itemId)
}

async function pass(how: 'send' | 'skip'): Promise<void> {
  if (sending.value) return
  sending.value = how
  failure.value = null
  const body: ContinueRequest =
    how === 'skip'
      ? { selected: [], notes: {}, added: [] }
      : {
          selected: [...picks],
          notes: Object.fromEntries([...picks].filter((id) => notes[id]?.trim()).map((id) => [id, notes[id]!.trim()])),
          added: addedOut.value.map((q) => ({ text: q.text.trim(), addressed_to: q.to ? [q.to] : [] })),
        }
  try {
    await api.post('/api/v1/apps/review/jobs/{job_id}/agenda/continue', { ...path.value, body })
    await props.run.refreshTurns()
    emit('done')
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    failure.value = cause.status === 409 ? 'This gate has already been answered.' : (cause.detail ?? cause.message)
  } finally {
    sending.value = null
  }
}
</script>

<template>
  <div class="agenda">
    <PEmpty v-if="loadFailure" title="Could not load your agenda" tone="bad" icon="alert">
      {{ loadFailure }}
      <template #actions><PButton @click="load">Try again</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!view" :lines="8" />
    <PEmpty v-else-if="!view.gate_open && !view.items.length" title="There is no open agenda" icon="check">
      The panel has moved past this decision.
      <template #actions><PButton @click="emit('done')">See the panel</PButton></template>
    </PEmpty>
    <PEmpty v-else-if="!view.gate_open && !chaired" title="This review ran without a chair" icon="check">
      Nobody held a gate, so the panel followed its protocol on its own. Chair a review when you start it to pick what the debate argues.
      <template #actions><PButton @click="emit('done')">See the panel</PButton></template>
    </PEmpty>
    <template v-else-if="!view.gate_open">
      <header class="yours">
        <span class="pn-label">Your decision</span>
        <h2>The agenda you set</h2>
        <p>{{ sent.length ? `You sent ${sent.length} of ${view.items.length} items to the debate.` : 'You skipped the debate.' }} The rest stayed in the record.</p>
      </header>
      <section v-if="sent.length" aria-label="Sent to the debate">
        <h3>Sent to the debate<span class="n">{{ sent.length }}</span></h3>
        <ul class="items">
          <AgendaRow v-for="item in sent" :key="item.item_id" :item="item" picked settled disabled :people="people" :scores="item.kind === 'contested' ? contestedScores(item, people.ids, run.snapshot, run.criteria) : null" />
        </ul>
      </section>
      <details v-if="kept.length" class="kept">
        <summary>{{ kept.length }} {{ kept.length === 1 ? 'item' : 'items' }} stayed in the record</summary>
        <ul class="items">
          <AgendaRow v-for="item in kept" :key="item.item_id" :item="item" :picked="false" settled disabled :people="people" :scores="null" />
        </ul>
      </details>
    </template>
    <template v-else>
      <header class="yours">
        <span class="pn-label">Waiting for you</span>
        <h2>Your agenda</h2>
        <p>The panel has finished its independent assessments. Pick what the debate argues. Everything else stays in the record.</p>
      </header>

      <section v-for="g in groups" :key="g.kind" :aria-label="g.label">
        <h3>{{ g.label }}<span class="n">{{ g.items.length }}</span></h3>
        <ul class="items">
          <AgendaRow
            v-for="item in g.items"
            :key="item.item_id"
            v-model:note="notes[item.item_id]"
            :item="item"
            :picked="picks.has(item.item_id)"
            :people="people"
            :scores="item.kind === 'contested' ? contestedScores(item, people.ids, run.snapshot, run.criteria) : null"
            :disabled="!!sending"
            @toggle="toggle(item.item_id, $event)"
          />
        </ul>
      </section>
      <p v-if="!groups.length" class="plain">The panel found nothing to put in front of you. You can add a question of your own or skip the debate.</p>

      <section aria-label="Your own questions">
        <h3>Your own questions</h3>
        <AddedQuestions v-model="added" :seats="seats" :people="people" :disabled="!!sending" />
      </section>

      <footer role="group" aria-label="Decide">
        <div class="lines">
          <p>{{ boundLine }}</p>
          <p v-if="earlierLine" class="muted">{{ earlierLine }}</p>
          <p v-if="canAnswer && !count" class="muted">Pick an item to send, or skip the debate.</p>
          <p v-if="failure" class="bad" role="alert">{{ failure }}</p>
        </div>
        <div class="actions">
          <PButton variant="ghost" :disabled="!!sending" :loading="sending === 'skip'" @click="pass('skip')">Skip the debate</PButton>
          <PButton variant="primary" icon-right="right" :disabled="!!sending || !count || !canAnswer" :loading="sending === 'send'" @click="pass('send')">{{ count ? `Send ${count} to the panel` : 'Send to the panel' }}</PButton>
        </div>
      </footer>
    </template>
  </div>
</template>

<style scoped>
/* Long enough to read in one pass on a wide panel without sprawling across it. */
.agenda {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  max-width: 920px;
  margin-inline: auto;
}

header {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

h2 {
  font-size: var(--pn-text-xl);
  font-weight: 600;
  letter-spacing: -0.024em;
  line-height: 1.15;
}

/* The gate is the human's: a solid ink rule, not the panel's hatch. */
header.yours {
  padding-left: calc(var(--pn-rule-own) + var(--pn-space-4));
  box-shadow: inset var(--pn-rule-own) 0 0 var(--pn-own-you);
}

header p,
.plain {
  max-width: 68ch;
  color: var(--pn-text-muted);
}

section {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

h3 {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.n {
  color: var(--pn-text-faint);
  font-family: var(--pn-font-mono);
  font-size: 12px;
  font-weight: 400;
}

.items {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.kept summary {
  display: inline-flex;
  align-items: center;
  min-height: var(--pn-control-height);
  padding-inline: var(--pn-space-3);
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  font-weight: 500;
  cursor: pointer;
}

.kept summary:hover {
  color: var(--pn-text);
  background: var(--pn-surface-muted);
}

.kept[open] summary {
  margin-bottom: var(--pn-space-3);
}

/* The decision stays in reach however long the agenda runs: a bar lifted off the sheet. */
footer {
  position: sticky;
  bottom: var(--pn-space-3);
  z-index: 3;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2) var(--pn-space-4);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-3) var(--pn-space-4);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface-raised);
  box-shadow: var(--pn-shadow-float);
}

.lines {
  display: flex;
  flex: 1 1 320px;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  font-size: var(--pn-text-sm);
}

.muted {
  color: var(--pn-text-muted);
}

.bad {
  color: var(--pn-danger);
  overflow-wrap: anywhere;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

/* A phone keeps its height for the agenda: the buttons share one row. */
@media (max-width: 700px) {
  footer {
    bottom: var(--pn-space-2);
    padding: var(--pn-space-2) var(--pn-space-3);
  }

  .actions {
    flex: 1 1 100%;
    flex-wrap: nowrap;
    justify-content: space-between;
  }
}
</style>
