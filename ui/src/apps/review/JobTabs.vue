<script setup lang="ts">
// The body of a review's tab: report, deliberation, record or interviews.
import { useRouter } from 'vue-router'
import type { CitationSelection } from '../../kernel/run/adapters'
import { roster } from '../../kernel/run/display'
import InterviewPanel from '../../kernel/run/InterviewPanel.vue'
import LedgerTable from '../../kernel/run/LedgerTable.vue'
import RunConsole from '../../kernel/run/RunConsole.vue'
import type { RunStore } from '../../kernel/stores/run'
import type { Job } from './api'
import ReportWorkspace from './report/ReportWorkspace.vue'

defineProps<{ tab: string; job: Job; run: RunStore }>()
defineEmits<{ status: [] }>()
const router = useRouter()

function openCitation(selection: CitationSelection): void {
  const span = selection.citation.spanId
  if (!span) return
  void router.push({ name: 'source', params: { sourceId: span.replace(/:[^:]*$/, '') }, query: { span } })
}
</script>

<template>
  <ReportWorkspace v-if="tab === 'report' && job.report" :run="run" :report-id="job.report.reportId" :revision="job.report.revision" :source-ids="job.sourceIds" />
  <div v-else-if="tab === 'run'" class="pad"><RunConsole :run-id="job.runId" @status="$emit('status')" @citation="openCitation" /></div>
  <div v-else-if="tab === 'record'" class="pad"><LedgerTable :entries="run.ledger" :roster="roster(run.participants)" :criteria="run.criteria" @citation="openCitation" /></div>
  <div v-else-if="tab === 'ask'" class="pad"><InterviewPanel :run-id="job.runId" @citation="openCitation" /></div>
</template>

<style scoped>
.pad {
  padding: 20px 32px 40px;
}

@media (max-width: 700px) {
  .pad {
    padding: 16px;
  }
}
</style>
