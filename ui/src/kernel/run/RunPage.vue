<script setup lang="ts">
// A run on its own, for runs of any app: the live console and its ledger.
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useRunStore } from '../stores/run'
import PPage from '../ui/PPage.vue'
import type { CitationSelection } from './adapters'
import RunConsole from './RunConsole.vue'

const props = defineProps<{ runId: string }>()
const router = useRouter()
const run = computed(() => useRunStore(props.runId))

function openCitation(selection: CitationSelection): void {
  const span = selection.citation.spanId
  if (!span) return
  void router.push({ name: 'source', params: { sourceId: span.replace(/:[^:]*$/, '') }, query: { span, run: props.runId } })
}
</script>

<template>
  <PPage class="run-page" :crumbs="[{ label: 'Runs', to: '/runs' }]" :title="run.run?.title || runId" wide>
    <template #meta>
      <span v-if="run.run?.title" class="pn-mono pn-faint">{{ runId }}</span>
      <span v-if="run.run?.app">{{ run.run.app }}</span>
      <span v-if="run.run" class="pn-num">{{ run.participants.length }} {{ run.participants.length === 1 ? 'seat' : 'seats' }} · {{ run.criteria.length }} criteria</span>
      <span v-if="run.run?.lineup" class="pn-mono pn-faint">{{ run.run.lineup }}</span>
    </template>
    <RunConsole :run-id="runId" ledger interventions @citation="openCitation" />
  </PPage>
</template>

<style scoped>
.run-page :deep(.pn-mono),
.run-page :deep(code) {
  font-size: var(--pn-text-xs);
}
</style>
