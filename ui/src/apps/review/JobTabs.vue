<script setup lang="ts">
// The body of a review's tab: the paper, the panel's seats, the agenda, the
// reviewer's worksheet or the report, and the record. Every tab shares one record context, so event
// links work everywhere, and a cited span in the main document opens on the paper.
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { provideRecord } from '../../kernel/record/context'
import { useSeatResolver } from '../../kernel/record/seats'
import type { CitationSelection, LedgerCitation } from '../../kernel/run/adapters'
import { roster } from '../../kernel/run/display'
import type { RunStore } from '../../kernel/stores/run'
import type { Job } from './api'
import type { Worksheet } from './worksheet/api'

const AgendaPanel = defineAsyncComponent(() => import('./agenda/AgendaPanel.vue'))
const RecordTab = defineAsyncComponent(() => import('./desk/RecordTab.vue'))
const ReviewDesk = defineAsyncComponent(() => import('./desk/ReviewDesk.vue'))
const JobPanel = defineAsyncComponent(() => import('./JobPanel.vue'))
const ReportPanel = defineAsyncComponent(() => import('./report/ReportPanel.vue'))
const ReviewWorksheet = defineAsyncComponent(() => import('./worksheet/ReviewWorksheet.vue'))

const props = defineProps<{ tab: string; job: Job; run: RunStore; activeReport: string | null; starting: string | null }>()
defineEmits<{ status: []; pick: [templateId: string]; build: [templateId: string]; watch: []; sheet: [sheet: Worksheet] }>()
const router = useRouter()
const route = useRoute()
const who = computed(() => roster(props.run.participants))
const byId = computed(() => new Map(props.run.ledger.map((e) => [e.eventId, e])))
// A program with no review form: the reviewer still has their report, and only that one.
const noForm = ref(false)
const roleJob = computed(() => ({ ...props.job, reports: props.job.reports.filter((r) => r.roleReport) }))

// A citation opens on its own words. The link keeps them, so a shared or reloaded
// link lands there too; a second click on the same citation finds them again.
function openSpan(c: LedgerCitation): void {
  const span = c.spanId
  if (!span) return
  const source = span.replace(/:[^:]*$/, '')
  const quote = c.quote || undefined
  if (source !== props.job.sourceIds[0]) return void router.push({ name: 'source', params: { sourceId: source }, query: { span, quote } })
  if (props.tab === 'paper' && route.query.span === span && route.query.quote === quote) return desk.value?.ground(span, quote ?? null)
  void router.replace({ query: { ...route.query, tab: 'paper', span, quote } })
}

function openCitation(selection: CitationSelection): void {
  openSpan(selection.citation)
}

// The paper stays mounted once opened: a PDF is slow to lay out and the reader's place matters.
const paperOpened = ref(props.tab === 'paper')
watch(() => props.tab, (t) => t === 'paper' && (paperOpened.value = true))
const focusSpan = computed(() => (typeof route.query.span === 'string' ? route.query.span : null))
const focusQuote = computed(() => (typeof route.query.quote === 'string' ? route.query.quote : null))
const desk = ref<{ ground: (span: string, quote: string | null) => void } | null>(null)
// Old links to the Ask tab land on the paper with Ask open beside it.
const evidence = computed(() => (route.query.tab === 'ask' ? 'ask' : typeof route.query.evidence === 'string' ? route.query.evidence : null))
const focusEvent = computed(() => (typeof route.query.event === 'string' ? route.query.event : null))

provideRecord({
  event: (id) => byId.value.get(id) ?? null,
  get roster() {
    return who.value
  },
  openCitation: openSpan,
  openEvent: (id) => void router.replace({ query: { tab: 'record', event: id } }),
  spanId: (seq) => (props.job.sourceIds[0] ? `${props.job.sourceIds[0]}:${String(seq).padStart(5, '0')}` : null),
  seat: useSeatResolver(() => props.run.runId),
})
</script>

<template>
  <ReviewDesk v-if="paperOpened" v-show="tab === 'paper'" ref="desk" :job="job" :run="run" :focus-span="focusSpan" :focus-quote="focusQuote" :evidence="evidence" />
  <ReviewWorksheet v-if="tab === 'review' && !noForm" :job="job" :run="run" @no-form="noForm = true" @sheet="$emit('sheet', $event)" />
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
  <div v-else-if="tab === 'record'" class="pad"><RecordTab :run="run" :focus="focusEvent" @citation="openCitation" /></div>
</template>

<style scoped>
.pad {
  padding: var(--pn-space-6) var(--pn-space-7) var(--pn-space-7);
}

@media (max-width: 700px) {
  .pad {
    padding: 20px;
  }
}
</style>
