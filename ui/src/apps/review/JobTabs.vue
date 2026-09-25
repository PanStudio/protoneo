<script setup lang="ts">
// The body of a review's tab: report, deliberation, record or interviews.
// Every tab shares one record context, so event links work everywhere.
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { provideRecord } from '../../kernel/record/context'
import RecordExplorer from '../../kernel/record/RecordExplorer.vue'
import type { CitationSelection, LedgerCitation } from '../../kernel/run/adapters'
import { roster } from '../../kernel/run/display'
import InterviewPanel from '../../kernel/run/InterviewPanel.vue'
import RunConsole from '../../kernel/run/RunConsole.vue'
import type { RunStore } from '../../kernel/stores/run'
import type { Job } from './api'
import ReportWorkspace from './report/ReportWorkspace.vue'

const props = defineProps<{ tab: string; job: Job; run: RunStore }>()
defineEmits<{ status: [] }>()
const router = useRouter()
const route = useRoute()
const who = computed(() => roster(props.run.participants))
const byId = computed(() => new Map(props.run.ledger.map((e) => [e.eventId, e])))

function openSpan(c: LedgerCitation): void {
  const span = c.spanId
  if (!span) return
  void router.push({ name: 'source', params: { sourceId: span.replace(/:[^:]*$/, '') }, query: { span } })
}

function openCitation(selection: CitationSelection): void {
  openSpan(selection.citation)
}

provideRecord({
  event: (id) => byId.value.get(id) ?? null,
  get roster() {
    return who.value
  },
  openCitation: openSpan,
  openEvent: (id) => void router.replace({ query: { tab: 'record', event: id } }),
  spanId: (seq) => (props.job.sourceIds[0] ? `${props.job.sourceIds[0]}:${String(seq).padStart(5, '0')}` : null),
})
</script>

<template>
  <ReportWorkspace v-if="tab === 'report' && job.report" :run="run" :report-id="job.report.reportId" :revision="job.report.revision" :source-ids="job.sourceIds" />
  <div v-else-if="tab === 'run'" class="pad"><RunConsole :run-id="job.runId" @status="$emit('status')" @citation="openCitation" /></div>
  <div v-else-if="tab === 'record'" class="pad">
    <RecordExplorer :run="run" :focus="typeof route.query.event === 'string' ? route.query.event : null" @citation="openCitation" />
  </div>
  <div v-else-if="tab === 'ask'" class="pad"><InterviewPanel :run-id="job.runId" @citation="openCitation" /></div>
</template>

<style scoped>
.pad {
  padding: 28px 40px 56px;
}

@media (max-width: 700px) {
  .pad {
    padding: 20px;
  }
}
</style>
