<script setup lang="ts">
// The panel's work on one review, as it happened.
import type { CitationSelection } from '../../kernel/run/adapters'
import RunConsole from '../../kernel/run/RunConsole.vue'
import type { RunStore } from '../../kernel/stores/run'
import type { Job } from './api'

defineProps<{ job: Job; run: RunStore }>()
defineEmits<{ status: []; citation: [selection: CitationSelection] }>()
</script>

<template>
  <RunConsole :run-id="job.runId" interventions gates-elsewhere @status="$emit('status')" @citation="$emit('citation', $event)" />
</template>
