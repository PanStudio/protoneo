<script setup lang="ts">
// One decision: the live deliberation (the kernel run console) and, once the
// panel has decided, the ADR-style decision record.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { provideRecord } from '../../kernel/record/context'
import type { CitationSelection, LedgerCitation } from '../../kernel/run/adapters'
import { roster as makeRoster, runWords } from '../../kernel/run/display'
import RunConsole from '../../kernel/run/RunConsole.vue'
import { useRunStore, type RunStore } from '../../kernel/stores/run'
import PButton from '../../kernel/ui/PButton.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PTabs from '../../kernel/ui/PTabs.vue'
import AdrReport from './AdrReport.vue'
import { optionLabels } from './api'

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
const finished = computed(() => s.value.runStatus === 'completed')
const words = computed(() => runWords(s.value.runStatus, s.value.run?.error, s.value.run?.stopReason))
const tab = ref(finished.value ? 'record' : 'deliberation')
const tabs = computed(() => [
  { id: 'deliberation', label: 'Deliberation' },
  { id: 'record', label: 'Decision record' },
])
watch(finished, (done, was) => {
  if (done && was === false) tab.value = 'record'
})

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
  <PPage :crumbs="[{ label: 'Decisions', to: '/decision' }]" :title="s.run?.title || runId" :wide="tab === 'deliberation'">
    <template #meta>
      <!-- On the deliberation tab the console strip carries the status. -->
      <PStatus v-if="tab === 'record'" :status="s.runStatus" :label="words.label" />
      <span v-for="(label, id) in labels" :key="id" class="opt"><b>{{ id }}</b>{{ label }}</span>
      <span class="pn-mono pn-faint">{{ runId }}</span>
    </template>
    <template #actions>
      <PButton size="sm" variant="ghost" :to="{ name: 'run', params: { runId } }">Open in Runs</PButton>
    </template>
    <template #tabs><PTabs v-model="tab" :tabs="tabs" label="Decision views" /></template>

    <RunConsole v-if="tab === 'deliberation'" :run-id="runId" ledger interventions @citation="(sel: CitationSelection) => openCitation(sel.citation)" />
    <AdrReport v-else :run-id="runId" :finished="finished" :labels="labels" :roster="people" :event="(id) => eventsById[id] ?? null" @citation="openCitation" />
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
