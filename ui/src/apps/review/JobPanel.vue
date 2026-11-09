<script setup lang="ts">
// The panel's work on one review: the run as it happened, or the full record
// behind it. An event link lands on the record.
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import RecordExplorer from '../../kernel/record/RecordExplorer.vue'
import type { CitationSelection } from '../../kernel/run/adapters'
import RunConsole from '../../kernel/run/RunConsole.vue'
import type { RunStore } from '../../kernel/stores/run'
import PTabs from '../../kernel/ui/PTabs.vue'
import type { Job } from './api'

defineProps<{ job: Job; run: RunStore }>()
defineEmits<{ status: []; citation: [selection: CitationSelection] }>()
const route = useRoute()
const router = useRouter()

const view = computed({
  get: () => (route.query.view === 'record' ? 'record' : 'timeline'),
  set: (next: string) => void router.replace({ query: { ...route.query, view: next } }),
})
</script>

<template>
  <PTabs v-model="view" class="switch" label="Panel view" :tabs="[{ id: 'timeline', label: 'Timeline' }, { id: 'record', label: 'Record' }]" />
  <RunConsole v-if="view === 'timeline'" :run-id="job.runId" interventions gates-elsewhere @status="$emit('status')" @citation="$emit('citation', $event)" />
  <RecordExplorer v-else :run="run" :focus="typeof route.query.event === 'string' ? route.query.event : null" @citation="$emit('citation', $event)" />
</template>

<style scoped>
.switch {
  margin-bottom: var(--pn-space-3);
}
</style>
