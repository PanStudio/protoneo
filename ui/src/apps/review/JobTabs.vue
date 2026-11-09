<script setup lang="ts">
// The body of a review's tab: the paper, the reviewer's worksheet or the report,
// the panel's work, and interviews. Every tab shares one record context, so event
// links work everywhere, and a cited span in the main document opens on the paper.
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { provideRecord } from '../../kernel/record/context'
import type { CitationSelection, LedgerCitation } from '../../kernel/run/adapters'
import { roster } from '../../kernel/run/display'
import InterviewPanel from '../../kernel/run/InterviewPanel.vue'
import type { RunStore } from '../../kernel/stores/run'
import type { Job } from './api'
import AgendaPanel from './agenda/AgendaPanel.vue'
import ReviewDesk from './desk/ReviewDesk.vue'
import JobPanel from './JobPanel.vue'
import ReportPanel from './report/ReportPanel.vue'
import ReviewWorksheet from './worksheet/ReviewWorksheet.vue'

const props = defineProps<{ tab: string; job: Job; run: RunStore; activeReport: string | null; starting: string | null }>()
defineEmits<{ status: []; pick: [templateId: string]; build: [templateId: string]; watch: [] }>()
const router = useRouter()
const route = useRoute()
const who = computed(() => roster(props.run.participants))
const byId = computed(() => new Map(props.run.ledger.map((e) => [e.eventId, e])))
// A program with no review form: the reviewer still has their report, and only that one.
const noForm = ref(false)
const roleJob = computed(() => ({ ...props.job, reports: props.job.reports.filter((r) => r.roleReport) }))

function openSpan(c: LedgerCitation): void {
  const span = c.spanId
  if (!span) return
  const source = span.replace(/:[^:]*$/, '')
  if (source === props.job.sourceIds[0]) void router.replace({ query: { ...route.query, tab: 'paper', span } })
  else void router.push({ name: 'source', params: { sourceId: source }, query: { span } })
}

function openCitation(selection: CitationSelection): void {
  openSpan(selection.citation)
}

// The paper stays mounted once opened: a PDF is slow to lay out and the reader's place matters.
const paperOpened = ref(props.tab === 'paper')
watch(() => props.tab, (t) => t === 'paper' && (paperOpened.value = true))
const focusSpan = computed(() => (typeof route.query.span === 'string' ? route.query.span : null))

provideRecord({
  event: (id) => byId.value.get(id) ?? null,
  get roster() {
    return who.value
  },
  openCitation: openSpan,
  openEvent: (id) => void router.replace({ query: { tab: 'panel', view: 'record', event: id } }),
  spanId: (seq) => (props.job.sourceIds[0] ? `${props.job.sourceIds[0]}:${String(seq).padStart(5, '0')}` : null),
})
</script>

<template>
  <ReviewDesk v-if="paperOpened" v-show="tab === 'paper'" :job="job" :run="run" :focus-span="focusSpan" />
  <ReviewWorksheet v-if="tab === 'review' && !noForm" :job="job" :run="run" @no-form="noForm = true" />
  <ReportPanel
    v-else-if="tab === 'report' || tab === 'review'"
    :job="tab === 'review' ? roleJob : job"
    :run="run"
    :active="activeReport"
    :starting="starting"
    @pick="$emit('pick', $event)"
    @build="$emit('build', $event)"
    @watch="$emit('watch')"
    @status="$emit('status')"
  />
  <div v-else-if="tab === 'agenda'" class="pad"><AgendaPanel :job="job" :run="run" @done="$emit('watch')" /></div>
  <div v-else-if="tab === 'panel'" class="pad"><JobPanel :job="job" :run="run" @status="$emit('status')" @citation="openCitation" /></div>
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
