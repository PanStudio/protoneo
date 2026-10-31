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
  void router.push({ name: 'source', params: { sourceId: span.replace(/:[^:]*$/, '') }, query: { span } })
}
</script>

<template>
  <PPage :crumbs="[{ label: 'Runs', to: '/runs' }]" :title="run.run?.title || runId" wide>
    <template #meta>
      <span class="pn-mono pn-faint">{{ runId }}</span>
      <span v-if="run.run?.app">{{ run.run.app }}</span>
      <span>{{ run.participants.length }} participants · {{ run.criteria.length }} criteria</span>
    </template>
    <RunConsole :run-id="runId" ledger interventions @citation="openCitation" />
  </PPage>
</template>
