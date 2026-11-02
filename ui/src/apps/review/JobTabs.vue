<script setup lang="ts">
// The body of a review's tab: the paper, reports, deliberation, record or
// interviews. Every tab shares one record context, so event links work everywhere,
// and a cited span in the main document opens on the paper.
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { provideRecord } from '../../kernel/record/context'
import RecordExplorer from '../../kernel/record/RecordExplorer.vue'
import type { CitationSelection, LedgerCitation } from '../../kernel/run/adapters'
import { roster } from '../../kernel/run/display'
import InterviewPanel from '../../kernel/run/InterviewPanel.vue'
import RunConsole from '../../kernel/run/RunConsole.vue'
import type { RunStore } from '../../kernel/stores/run'
import type { Job } from './api'
import ReviewDesk from './desk/ReviewDesk.vue'
import ReportPanel from './report/ReportPanel.vue'

const props = defineProps<{ tab: string; job: Job; run: RunStore; activeReport: string | null; starting: string | null }>()
defineEmits<{ status: []; pick: [templateId: string]; build: [templateId: string]; watch: [] }>()
const router = useRouter()
const route = useRoute()
const who = computed(() => roster(props.run.participants))
const byId = computed(() => new Map(props.run.ledger.map((e) => [e.eventId, e])))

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
  openEvent: (id) => void router.replace({ query: { tab: 'record', event: id } }),
  spanId: (seq) => (props.job.sourceIds[0] ? `${props.job.sourceIds[0]}:${String(seq).padStart(5, '0')}` : null),
})
</script>

<template>
  <ReviewDesk v-if="paperOpened" v-show="tab === 'paper'" :job="job" :run="run" :focus-span="focusSpan" />
  <ReportPanel
    v-if="tab === 'report'"
    :job="job"
    :run="run"
    :active="activeReport"
    :starting="starting"
    @pick="$emit('pick', $event)"
    @build="$emit('build', $event)"
    @watch="$emit('watch')"
    @status="$emit('status')"
  />
  <div v-else-if="tab === 'run'" class="pad"><RunConsole :run-id="job.runId" interventions gates-elsewhere @status="$emit('status')" @citation="openCitation" /></div>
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
