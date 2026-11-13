<script setup lang="ts">
// A run on its own, for runs of any app: what it means for you now (the
// decision bar), then the live console and its ledger.
import { computed, onBeforeUnmount, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAppsStore } from '../stores/apps'
import { useRunStore } from '../stores/run'
import PButton from '../ui/PButton.vue'
import PPage from '../ui/PPage.vue'
import { formatWhen } from '../ui/status'
import type { CitationSelection } from './adapters'
import RunConsole from './RunConsole.vue'

const props = defineProps<{ runId: string }>()
const router = useRouter()
const run = computed(() => useRunStore(props.runId))
const apps = useAppsStore()
const appLabel = computed(() => {
  const name = run.value.run?.app
  return name ? (apps.all.find((a) => a.name === name)?.label ?? name) : null
})
// The app's own page for this run: a review run opens its paper's review.
const home = computed(() => {
  const r = run.value.run
  return r ? apps.runPage({ app: r.app, id: props.runId, meta: r.meta }) : null
})
const seats = computed(() => run.value.participants.length)
const criteria = computed(() => run.value.criteria.length)
// The page waits for the run's record and then sets in whole, so its head never
// pushes the console down. The console owns the stream; the page only loads.
const known = computed(() => !!run.value.run || run.value.status === 'error')
watch(
  run,
  (next, prev) => {
    prev?.detach()
    next.attach(false)
  },
  { immediate: true },
)
onBeforeUnmount(() => run.value.detach())

function openCitation(selection: CitationSelection): void {
  const span = selection.citation.spanId
  if (!span) return
  void router.push({ name: 'source', params: { sourceId: span.replace(/:[^:]*$/, '') }, query: { span, run: props.runId } })
}
</script>

<template>
  <div v-if="!known" class="run-wait" role="status" aria-label="Loading the run" />
  <PPage v-else class="run-page" :crumbs="[{ label: 'Runs', to: '/runs' }]" :title="run.run?.title || runId" wide>
    <template #meta>
      <span v-if="appLabel" class="sign"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />{{ appLabel }} run</span>
      <span v-if="run.run?.startedAt || run.run?.createdAt">Started {{ formatWhen(run.run.startedAt ?? run.run.createdAt) }}</span>
      <span v-if="run.run" class="pn-num">{{ seats }} {{ seats === 1 ? 'seat' : 'seats' }} · {{ criteria }} {{ criteria === 1 ? 'criterion' : 'criteria' }}</span>
      <span v-if="run.run?.lineup">Lineup <span class="pn-mono">{{ run.run.lineup }}</span></span>
      <span v-if="run.run?.title" class="pn-mono pn-faint" title="Run id">{{ runId }}</span>
    </template>
    <template v-if="home" #actions>
      <PButton :to="home.to">{{ home.label }}</PButton>
    </template>
    <RunConsole :run-id="runId" ledger interventions decision @citation="openCitation" />
  </PPage>
</template>

<style scoped>
.run-wait {
  flex: 1;
}

.sign {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.run-page :deep(.pn-mono),
.run-page :deep(code) {
  font-size: var(--pn-text-xs);
}
</style>
