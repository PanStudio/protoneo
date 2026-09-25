<script setup lang="ts">
// One review job: its report, the live deliberation behind it, and the panel
// to question. The job is polled until its report is built.
import '../../kernel/run/run.css'
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import InterviewPanel from '../../kernel/run/InterviewPanel.vue'
import RunConsole from '../../kernel/run/RunConsole.vue'
import type { CitationSelection } from '../../kernel/run/adapters'
import { statusLabel, statusTone } from '../../kernel/run/display'
import type { Job } from './api'
import ReportView from './ReportView.vue'
import { useReviewStore } from './store'

const props = defineProps<{ jobId: string }>()
const review = useReviewStore()
const route = useRoute()
const router = useRouter()

type Tab = 'report' | 'run' | 'ask'
const TABS: { id: Tab; label: string }[] = [
  { id: 'report', label: 'Report' },
  { id: 'run', label: 'Deliberation' },
  { id: 'ask', label: 'Ask the panel' },
]

const job = shallowRef<Job | null>(null)
const failure = ref<string | null>(null)
const rebuilding = ref(false)
const tab = computed<Tab>(() => (TABS.some((t) => t.id === route.query.tab) ? (route.query.tab as Tab) : job.value?.report ? 'report' : 'run'))
let timer: ReturnType<typeof setTimeout> | null = null

const settled = computed(() => {
  const j = job.value
  if (!j) return false
  const runEnded = ['completed', 'failed', 'cancelled'].includes(j.runStatus)
  return (runEnded && (j.report?.status === 'completed' || j.report?.status === 'partial' || j.report?.status === 'edited')) || !!j.reportError || j.runStatus === 'failed' || j.runStatus === 'cancelled'
})

async function refresh(): Promise<void> {
  if (timer) clearTimeout(timer)
  try {
    job.value = await review.getJob(props.jobId)
    failure.value = null
  } catch (cause) {
    failure.value = cause instanceof ApiError ? cause.message : String(cause)
  }
  if (!settled.value) timer = setTimeout(() => void refresh(), 3000)
}

async function rebuild(): Promise<void> {
  rebuilding.value = true
  try {
    job.value = await review.rebuildReport(props.jobId)
    void refresh()
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    rebuilding.value = false
  }
}

function setTab(id: Tab): void {
  void router.replace({ query: { ...route.query, tab: id } })
}

function openCitation(selection: CitationSelection): void {
  if (!selection.citation.spanId) return
  void router.push({ name: 'source', params: { sourceId: selection.citation.spanId.replace(/:[^:]*$/, '') }, query: { span: selection.citation.spanId } })
}

watch(() => props.jobId, () => void refresh(), { immediate: true })
onBeforeUnmount(() => timer && clearTimeout(timer))
</script>

<template>
  <div class="job">
    <p v-if="failure" class="pn-error">{{ failure }}</p>
    <template v-if="job">
      <header class="head">
        <h1>{{ job.title }}</h1>
        <span class="pn-badge" :data-tone="statusTone(job.runStatus)">{{ statusLabel(job.runStatus) }}</span>
        <span class="pn-muted">{{ job.programId }}, as {{ job.role }}</span>
        <span v-if="job.stopReason" class="pn-muted">stopped: {{ job.stopReason }}</span>
      </header>
      <p v-if="job.runError" class="pn-error">{{ job.runError }}</p>
      <p v-if="job.reportError" class="pn-error">The report could not be built: {{ job.reportError }}</p>

      <nav class="tabs" role="tablist">
        <button v-for="t in TABS" :key="t.id" type="button" role="tab" class="tab" :aria-selected="tab === t.id" @click="setTab(t.id)">
          {{ t.label }}
        </button>
      </nav>

      <template v-if="tab === 'report'">
        <ReportView v-if="job.report" :run-id="job.runId" :report-id="job.report.reportId" :revision="job.report.revision" :source-ids="job.sourceIds" />
        <p v-else-if="settled" class="pn-muted">This job has no report.</p>
        <p v-else class="pn-muted">The report is built when the deliberation finishes. Follow it under Deliberation.</p>
        <button v-if="settled && job.runStatus === 'completed'" type="button" class="pn-btn rebuild" :disabled="rebuilding" @click="rebuild">
          {{ rebuilding ? 'Rebuilding' : 'Rebuild the report' }}
        </button>
      </template>
      <RunConsole v-else-if="tab === 'run'" :run-id="job.runId" @status="() => void refresh()" @citation="openCitation" />
      <InterviewPanel v-else :run-id="job.runId" @citation="openCitation" />
    </template>
    <p v-else-if="!failure" class="pn-muted">Loading the job.</p>
  </div>
</template>

<style scoped>
.job {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
}

h1 {
  font-size: 20px;
}

.tabs {
  display: flex;
  gap: var(--pn-space-1);
  border-bottom: 1px solid var(--pn-border);
}

.tab {
  font: inherit;
  padding: var(--pn-space-2) var(--pn-space-3);
  border: 0;
  background: none;
  cursor: pointer;
  color: var(--pn-text-muted);
}

.tab[aria-selected='true'] {
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-accent);
}

.rebuild {
  align-self: flex-start;
}
</style>
