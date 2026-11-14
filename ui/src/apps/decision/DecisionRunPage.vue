<script setup lang="ts">
// One decision: the route (the panel's phases, then the record and your
// choice) with your move beside it, over the view of the leg you are on: the
// live deliberation (the kernel run console) or the decision record.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, toRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { provideRecord } from '../../kernel/record/context'
import type { CitationSelection, LedgerCitation } from '../../kernel/run/adapters'
import { roster as makeRoster, runWords } from '../../kernel/run/display'
import RunConsole from '../../kernel/run/RunConsole.vue'
import { useRunStore, type RunStore } from '../../kernel/stores/run'
import PButton from '../../kernel/ui/PButton.vue'
import PPage from '../../kernel/ui/PPage.vue'
import type { Move } from '../../kernel/ui/move'
import PRouteMove from '../../kernel/ui/PRouteMove.vue'
import type { RouteLeg } from '../../kernel/ui/PRoute.vue'
import type { Stage } from '../../kernel/ui/PStageRail.vue'
import AdrReport from './AdrReport.vue'
import { CHOICE, optionLabels } from './api'
import { useDecisionStore } from './store'
import { useAdrRecord } from './record'
import { panelStages } from './stages'

const props = defineProps<{ runId: string }>()
const router = useRouter()

const s = shallowRef<RunStore>(useRunStore(props.runId))
s.value.attach()
watch(
  () => props.runId,
  (next) => {
    s.value.detach()
    s.value = useRunStore(next)
    s.value.attach()
  },
)
onBeforeUnmount(() => s.value.detach())

const labels = computed(() => optionLabels(s.value.run?.meta ?? {}))
const people = computed(() => makeRoster(s.value.participants))
const eventsById = computed(() => Object.fromEntries(s.value.ledger.map((e) => [e.eventId, e])))
const status = computed(() => s.value.runStatus)
const finished = computed(() => status.value === 'completed')
const words = computed(() => runWords(status.value, s.value.run?.error, s.value.run?.stopReason))
const stopped = computed<string | null>(() => (status.value === 'failed' || status.value === 'cancelled' ? (words.value.sentence ?? s.value.run?.error ?? words.value.label ?? null) : null))
const record = reactive(useAdrRecord(toRef(props, 'runId'), finished))
const decisions = useDecisionStore()
const choice = computed(() => decisions.choiceOf(props.runId))
onMounted(() => void decisions.loadChoices())

const panel = computed(() => panelStages(s.value.run?.protocolPhases ?? [], s.value.steps.flatMap((step) => step.turns), status.value ?? ''))
const recordStages = computed<Stage[]>(() => {
  const written = !!record.report
  const write: Stage['state'] = stopped.value ? 'skipped' : !finished.value || !record.checked ? 'queued' : record.busy ? 'running' : written ? 'done' : 'waiting'
  const choose: Stage['state'] = choice.value ? 'done' : written ? 'waiting' : stopped.value ? 'skipped' : 'queued'
  return [
    { id: 'record', label: 'Write the record', owner: 'machine', state: write, detail: write === 'waiting' ? 'Ask the writer' : null },
    { id: 'choose', label: 'Your choice', owner: 'human', state: choose, detail: choice.value ? `You chose ${choice.value.option}` : null },
  ]
})
const legs = computed<RouteLeg[]>(() => [
  { id: 'panel', label: 'Panel', stages: panel.value },
  { id: 'record', label: 'Decision record', stages: recordStages.value },
])

const tab = ref(finished.value ? 'record' : 'panel')
watch(finished, (done, was) => {
  if (done && was === false) tab.value = 'record'
})

const proposed = computed(() => {
  const d = ((record.report?.structured.decisions ?? {}) as Record<string, { value?: unknown }>)[CHOICE]
  return d?.value === null || d?.value === undefined ? null : String(d.value)
})
const named = (id: string) => (labels.value[id] ? `${id}, ${labels.value[id]}` : id)

function stepOf(state: Stage['state']): string | null {
  const all = [...panel.value, ...recordStages.value]
  const at = all.findIndex((x) => x.state === state)
  return at >= 0 ? `Step ${at + 1} of ${all.length}` : null
}

const move = computed<Move<'panel' | 'build' | 'choose' | 'again'>>(() => {
  const onPanel = tab.value === 'panel'
  if (s.value.awaitingHuman.length) {
    return { state: 'waiting', title: 'Answer the panel', why: 'A seat on this panel is yours; the panel holds until you answer.', step: stepOf('waiting'), go: onPanel ? null : { id: 'panel', label: 'Answer the panel' } }
  }
  if (stopped.value) {
    const title = status.value === 'cancelled' ? 'The panel was cancelled before it decided' : 'The panel stopped before it decided'
    // Why it stopped is said once, below: the console's stop note or the record's.
    return { state: 'blocked', title, why: 'Start it again with the same record and options.', step: null, go: { id: 'again', label: 'Start it again', icon: 'play' } }
  }
  if (!finished.value) {
    const at = panel.value.find((x) => x.state === 'running')
    const title = status.value === 'paused' ? 'You paused the panel' : (at?.doing ?? 'The panel is at work')
    return { state: 'working', title, why: 'The record is written once the panel decides; read the arguments meanwhile.', step: stepOf('running'), go: onPanel ? null : { id: 'panel', label: 'Watch the panel' } }
  }
  if (!record.checked) return { state: 'working', title: 'Opening the decision record', why: null, step: null, go: null }
  if (record.busy) return { state: 'working', title: 'The writer is drafting the record', why: 'The decisions and the seats’ positions are copied from the ledger, not written.', step: stepOf('running'), go: null }
  if (!record.report) return { state: 'waiting', title: 'Have the record written', why: 'The panel has decided. The writer drafts the record from its ledger; then you choose.', step: stepOf('waiting'), go: { id: 'build', label: 'Write the record', icon: 'edit' } }
  if (!choice.value) {
    const why = proposed.value ? `The panel proposes ${named(proposed.value)}. The decision is yours.` : 'The panel has proposed. The decision is yours.'
    return { state: 'waiting', title: 'Choose the option', why, step: stepOf('waiting'), go: { id: 'choose', label: 'Choose the option' } }
  }
  return { state: 'done', title: `You chose ${named(choice.value.option)}`, why: 'Saved with the run. Export the record to file it beside the ADR.', step: null, go: null }
})

const view = ref<InstanceType<typeof AdrReport> | null>(null)

async function go(id: string): Promise<void> {
  if (id === 'again') await router.push({ name: 'decision-new', query: { again: props.runId } })
  else if (id === 'panel') tab.value = 'panel'
  else if (id === 'build') {
    tab.value = 'record'
    await record.build()
  } else if (id === 'choose') {
    tab.value = 'record'
    await nextTick()
    view.value?.focusChoice()
  }
}

function openCitation(citation: LedgerCitation): void {
  const span = citation.spanId
  if (!span) return
  void router.push({ name: 'source', params: { sourceId: span.replace(/:[^:]*$/, '') }, query: { span } })
}

provideRecord({
  event: (id) => eventsById.value[id] ?? null,
  get roster() {
    return people.value
  },
  openCitation,
})
</script>

<template>
  <PPage :crumbs="[{ label: 'Decisions', to: '/decision' }]" :title="s.run?.title || runId" :wide="tab === 'panel'" :hold="!s.run && s.status !== 'error'">
    <template #meta>
      <span v-for="(label, id) in labels" :key="id" class="opt"><b>{{ id }}</b>{{ label }}</span>
      <span class="pn-mono pn-faint id" title="Run id">{{ runId }}</span>
    </template>
    <template #actions>
      <PButton size="sm" variant="ghost" :to="{ name: 'run', params: { runId } }">Open in Runs</PButton>
    </template>
    <template #route>
      <PRouteMove v-model="tab" :legs="legs" :move="move" label="Views of this decision, along its route" @go="go" />
    </template>

    <RunConsole v-if="tab === 'panel'" :run-id="runId" ledger interventions stop-noted @citation="(sel: CitationSelection) => openCitation(sel.citation)" />
    <AdrReport
      v-else ref="view" :run-id="runId" :record="record" :finished="finished" :stopped="stopped" :proposed="proposed"
      :labels="labels" :roster="people" :event="(id) => eventsById[id] ?? null" @citation="openCitation"
    />
  </PPage>
</template>

<style scoped>
.opt,
.pn-mono {
  font-size: var(--pn-text-xs);
}

.opt {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  white-space: nowrap;
}

.id {
  padding-left: var(--pn-space-3);
  border-left: 1px solid var(--pn-border);
}

/* Narrow, the options stack and the id takes its own line: no rule. */
@container shell-main (max-width: 640px) {
  .id {
    padding-left: 0;
    border-left: 0;
  }
}

.opt b {
  min-width: 20px;
  padding: 0 5px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface);
  color: var(--pn-text);
  font-weight: 600;
  text-align: center;
}
</style>
