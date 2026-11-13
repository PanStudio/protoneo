<script setup lang="ts">
// The chair's checkpoint at the gate (spec 09): the gate leads with your two
// moves, the panel's proposals lie in pencil until you pick them, and your own
// questions are in ink. Sending or skipping passes the gate. On a wide page the
// gate and your questions stay beside the proposals; on a phone the gate rides
// the bottom of the screen while you pick.
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { roster } from '../../../kernel/run/display'
import { useKernelServices } from '../../../kernel/services'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PGate from '../../../kernel/ui/PGate.vue'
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
// The gate's reasons sit in the gate on a wide page and above the picks on a
// phone, where the gate rides the bottom of the screen; they render once.
const phone = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(max-width: 900px)') : null
const narrow = ref(phone?.matches ?? false)
const onPhone = (e: MediaQueryListEvent) => (narrow.value = e.matches)
phone?.addEventListener('change', onPhone)
onBeforeUnmount(() => phone?.removeEventListener('change', onPhone))
const INTRO = 'The panel has finished its independent assessments. Pick what the debate argues; everything else stays in the record.'
</script>

<template>
  <div :class="['agenda', { open: view?.gate_open }]">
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
      <PGate state="approved" title="The agenda you set" step="Before the debate">
        {{ sent.length ? `You sent ${sent.length} of ${view.items.length} items to the debate.` : 'You skipped the debate.' }} The rest stayed in the record.
      </PGate>
      <section v-if="sent.length" aria-labelledby="sent-h">
        <h3 id="sent-h"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Sent to the debate<span class="n">{{ sent.length }}</span></h3>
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
      <div class="decide">
        <PGate class="gate" title="Approve the agenda" step="Before the debate">
          <template v-if="!narrow">
            <p>{{ INTRO }}</p>
            <p class="muted">{{ boundLine }}</p>
            <p v-if="earlierLine" class="muted">{{ earlierLine }}</p>
          </template>
          <p v-if="canAnswer && !count" class="muted">Pick an item to send, or skip the debate.</p>
          <p v-if="failure" class="bad" role="alert">{{ failure }}</p>
          <template #actions>
            <PButton variant="ghost" :disabled="!!sending" :loading="sending === 'skip'" @click="pass('skip')">Skip the debate</PButton>
            <PButton variant="primary" icon-right="right" :disabled="!!sending || !count || !canAnswer" :loading="sending === 'send'" @click="pass('send')">{{ count ? `Send ${count} to the panel` : 'Send to the panel' }}</PButton>
          </template>
        </PGate>

        <section class="own" aria-labelledby="own-h">
          <h3 id="own-h"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Your own questions<span v-if="addedOut.length" class="n">{{ addedOut.length }}</span></h3>
          <p class="muted small">Questions the panel did not prepare. They go to the debate with what you pick.</p>
          <AddedQuestions v-model="added" :seats="seats" :people="people" :disabled="!!sending" />
        </section>
      </div>

      <div v-if="narrow" class="brief">
        <p>{{ INTRO }}</p>
        <p class="muted">{{ boundLine }}</p>
        <p v-if="earlierLine" class="muted">{{ earlierLine }}</p>
      </div>

      <div class="proposals">
        <p class="tally"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />{{ view.items.length }} proposed by the panel · <b>{{ picks.size }} on your agenda</b></p>
        <section v-for="g in groups" :key="g.kind" :aria-labelledby="`g-${g.kind}`">
          <h3 :id="`g-${g.kind}`">{{ g.label }}<span class="n">{{ g.items.length }}</span></h3>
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
      </div>
    </template>
  </div>
</template>

<style scoped>
/* Settled, the agenda reads as one column. Open, it is a desk: the panel's
   proposals on the left, your gate and your questions on the right. */
.agenda {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  max-width: 920px;
  margin-inline: auto;
  container-type: inline-size;
}

.agenda.open {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(300px, 380px);
  align-items: start;
  gap: var(--pn-space-6);
  max-width: 1280px;
}

.decide {
  grid-column: 2;
  grid-row: 1;
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-4));
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  min-width: 0;
  container-type: inline-size;
}

.proposals {
  grid-column: 1;
  grid-row: 1;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  min-width: 0;
}

/* A phone: the proposals first, your questions after, and the gate riding the
   bottom of the screen the whole way down, as the decision always in reach. */
@media (max-width: 900px) {
  .agenda.open {
    display: flex;
    flex-direction: column;
  }

  .decide {
    display: contents;
    container-type: normal;
  }


  .gate {
    order: 3;
    position: sticky;
    bottom: var(--pn-space-2);
    z-index: 3;
    box-shadow:
      inset 0 0 0 1.5px var(--pn-ink),
      var(--pn-shadow-float);
  }

  .own {
    order: 2;
  }

  .proposals {
    order: 1;
  }
}

.brief {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
}

.gate p + p {
  margin-top: 4px;
}

.tally {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.tally b {
  color: var(--pn-ink);
  font-weight: 650;
}

.plain {
  max-width: 68ch;
  color: var(--pn-text-muted);
}

section {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  min-width: 0;
}

h3 {
  display: flex;
  align-items: center;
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

.muted {
  color: var(--pn-text-muted);
}

.small {
  margin: calc(-1 * var(--pn-space-1)) 0 0;
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.bad {
  color: var(--pn-danger);
  overflow-wrap: anywhere;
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
</style>
