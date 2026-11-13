<script setup lang="ts">
// One review: the paper with the panel's work on it, the panel's seats, the
// agenda, the reviewer's form or the report, and the record. The header is calm:
// the paper's whole title with your move beside it, then the route of those
// views on one line. Report events on the run stream refresh the job; a slow
// poll covers a dropped stream.
import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import { stopReasonText } from '../../kernel/run/display'
import { useKernelServices } from '../../kernel/services'
import { useAppsStore } from '../../kernel/stores/apps'
import { useRunStore, type RunStore } from '../../kernel/stores/run'
import { useSourceStore } from '../../kernel/stores/source'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatDuration, formatWhen } from '../../kernel/ui/status'
import type { Job } from './api'
import ChairBar from './chair/ChairBar.vue'
import { phaseRail } from './chair/model'
import DeskMove from './desk/DeskMove.vue'
import DeskRoute from './desk/DeskRoute.vue'
import { deskMove, routeLegs } from './desk/route'
import { jobStages, nextAction, type SheetState } from './desk/stages'
import GoneState from './GoneState.vue'
import JobTabs from './JobTabs.vue'
import { jobStatus, roleLabel } from './format'
import { reportExported } from './report/exported'
import { useReviewStore } from './store'
import { toWorksheet, type Worksheet } from './worksheet/api'

const FormExportDialog = defineAsyncComponent(() => import('./export/FormExportDialog.vue'))

const props = defineProps<{ jobId: string }>()
const review = useReviewStore()
const apps = useAppsStore()
// The handoff to Write is a link by path; review never imports another app.
const writeServed = computed(() => apps.nav.some((a) => a.name === 'write'))
const route = useRoute()
const router = useRouter()
const { api } = useKernelServices()

const job = shallowRef<Job | null>(null)
const run = shallowRef<RunStore | null>(null)
const failure = ref<string | null>(null)
const missing = ref(false)
const starting = ref<string | null>(null)
const exporting = ref(false)
const sheet = shallowRef<SheetState | null>(null)
const sheetRead = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

const state = computed(() => (job.value ? jobStatus(job.value) : null))
const building = computed(() => !!job.value && (job.value.status === 'reporting' || job.value.reports.some((r) => r.status === 'building')))
const settled = computed(() => !!state.value && !building.value && ['completed', 'failed', 'cancelled'].includes(job.value?.runStatus ?? ''))
const reviewer = computed(() => job.value?.role === 'reviewer')
const docTab = computed(() => (reviewer.value ? 'review' : 'report'))
const tab = computed({
  // Old links name the tabs the Review and Panel tabs replaced.
  get: () => {
    const asked = typeof route.query.tab === 'string' ? route.query.tab : 'paper'
    if (asked === 'ask') return 'paper'
    if (asked === 'run') return 'panel'
    if (asked === 'panel' && route.query.view === 'record') return 'record'
    return asked === 'report' || asked === 'review' ? docTab.value : asked
  },
  set: (id: string) => void router.replace({ query: { ...route.query, tab: id } }),
})
const stages = computed(() =>
  job.value && run.value
    ? jobStages({
        runStatus: run.value.runStatus ?? job.value.runStatus ?? null,
        stopReason: job.value.stopReason ? stopReasonText(job.value.stopReason) : null,
        turns: Object.values(run.value.feed.turns),
        reportBuilding: building.value,
        reportReady: job.value.reports.some((r) => r.roleReport && ['completed', 'partial', 'edited'].includes(r.status)),
        reviewer: reviewer.value,
        sheet: sheet.value,
        reportExported: reportExported(job.value.runId),
        gate: gateAt(phaseRail(run.value.run?.protocolPhases ?? [], run.value.steps, run.value.runStatus, 'none')),
      })
    : [],
)
function gateAt(stops: { gate: boolean; state: string }[]): { at: number; of: number } | null {
  const gates = stops.filter((s) => s.gate)
  const at = gates.findIndex((s) => s.state === 'waiting')
  return at < 0 ? null : { at: at + 1, of: gates.length }
}
const next = computed(() => nextAction(stages.value, sheet.value))
// The route says whose move it is, so it waits for the run and the review form;
// read without them it would claim every step done before the form is.
const routeKnown = computed(() => !!job.value && sheetRead.value && (!run.value || !['idle', 'loading'].includes(run.value.status)))
const stopped = computed(() => (job.value && ['failed', 'cancelled'].includes(job.value.runStatus ?? '') ? (job.value.runError ?? (job.value.stopReason ? stopReasonText(job.value.stopReason) : 'It ended before the last step.')) : null))
const legs = computed(() => routeLegs(stages.value, docTab.value, run.value?.feed.events.length ?? 0))
const move = computed(() => deskMove({ stages: stages.value, next: next.value, tab: tab.value, live: !settled.value, stopped: stopped.value }))
const activeReport = computed({
  get: () => (typeof route.query.report === 'string' ? route.query.report : job.value?.reportTemplate ?? null),
  set: (id: string | null) => void router.replace({ query: { ...route.query, tab: docTab.value, report: id ?? undefined } }),
})
const program = computed(() => review.programs.find((p) => p.programId === job.value?.programId) ?? null)
// The reviewer completes the form on the Review tab; other roles keep the one-off fill.
const canExport = computed(() => !reviewer.value && !!program.value?.hasForm && job.value?.runStatus === 'completed')
const programName = computed(() => program.value?.name ?? job.value?.programId ?? '')
const wall = computed(() => Number(run.value?.run?.usage.wall_seconds))

function showSheet(next: Worksheet): void {
  const required = next.fields.filter((f) => f.required)
  sheet.value = { status: next.status, required: required.length, mine: required.filter((f) => !next.missing.includes(f.fieldId)).length }
}

async function loadSheet(): Promise<void> {
  if (!reviewer.value || job.value?.runStatus !== 'completed') {
    sheetRead.value = true
    return
  }
  try {
    showSheet(toWorksheet(await api.get('/api/v1/apps/review/jobs/{job_id}/worksheet', { path: { job_id: props.jobId } })))
  } catch {
    sheet.value = null
  }
  sheetRead.value = true
}

async function refresh(): Promise<void> {
  if (timer) clearTimeout(timer)
  try {
    job.value = await review.getJob(props.jobId)
    failure.value = null
    if (tab.value === 'paper' && job.value.sourceIds[0]) {
      const src = useSourceStore(job.value.sourceIds[0])
      void src.load()
      void src.loadStructure()
    }
    if (!run.value || run.value.runId !== job.value.runId) {
      run.value?.detach()
      run.value = useRunStore(job.value.runId)
      run.value.attach()
    }
    if (!sheet.value) void loadSheet()
  } catch (cause) {
    missing.value = !job.value && cause instanceof ApiError && cause.status === 404
    failure.value = cause instanceof ApiError ? cause.message : String(cause)
  }
  if (!settled.value && !missing.value) timer = setTimeout(() => void refresh(), building.value ? 8000 : 3000)
}

// Building runs the report writer (live inference), so it starts only on a click.
async function build(templateId: string): Promise<void> {
  starting.value = templateId
  try {
    job.value = await review.rebuildReport(props.jobId, templateId)
    activeReport.value = templateId
    void refresh()
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    starting.value = null
  }
}

// A section or a whole report landed: refresh now instead of waiting for the poll.
const reportEvents = computed(() => run.value?.feed.events.filter((e) => e.type === 'report_section_done' || e.type === 'report_completed').length ?? 0)
watch(reportEvents, (n, before) => n > before && void refresh())

if (tab.value === 'paper') {
  void import('./desk/ReviewDesk.vue')
  void import('pdfjs-dist')
}
watch(() => props.jobId, () => void refresh(), { immediate: true })
if (!review.programs.length) void review.loadPrograms()
onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
  run.value?.detach()
})
</script>

<template>
  <PPage :class="['job', { 'on-paper': tab === 'paper' || tab === 'review' || tab === 'report' }]" :crumbs="[{ label: 'Reviews', to: '/review' }, { label: programName }]" wide flush compact>
    <template #title>
      <p class="facts">
        <span v-if="!job" class="pn-faint">Opening the review</span>
        <template v-else>
          <PStatus :status="state!.status" :label="state!.label" />
          <span>{{ roleLabel(job.role) }}</span>
          <span v-if="programName" class="program">{{ programName }}</span>
          <span v-if="run?.participants.length" class="more">{{ run.participants.length }} participants</span>
          <span v-if="Number.isFinite(wall) && wall > 0" class="more">{{ formatDuration(wall) }}</span>
          <span class="more">{{ formatWhen(job.createdAt) }}</span>
          <span v-if="job.stopReason && job.runStatus !== 'completed'" class="pn-faint">{{ stopReasonText(job.stopReason) }}</span>
        </template>
      </p>
      <h1 :class="['paper-title', 'pn-source-title', { waiting: !job && !failure }]">{{ job?.title ?? 'Review' }}</h1>
    </template>
    <template v-if="job || !failure" #primary>
      <DeskMove :move="routeKnown ? move : null" @go="tab = $event" />
    </template>
    <template v-if="job || !failure" #route>
      <div v-if="!routeKnown" class="route-wait" aria-hidden="true" />
      <DeskRoute v-else v-model="tab" :legs="legs">
        <template v-if="job && (job.ensembleId || canExport || (!reviewer && writeServed && job.report?.status === 'completed'))">
          <PButton v-if="job.ensembleId" size="sm" variant="ghost" icon="scale" :to="{ name: 'ensemble', params: { ensembleId: job.ensembleId } }">Panel agreement</PButton>
          <PButton v-if="canExport" size="sm" variant="ghost" icon="export" @click="exporting = true">Fill venue form</PButton>
          <PButton v-if="!reviewer && writeServed && job.report?.status === 'completed'" size="sm" variant="ghost" icon="edit" :to="{ path: '/write/new', query: { reviewRunId: job.runId } }">
            Revise with Write
          </PButton>
        </template>
      </DeskRoute>
    </template>

    <GoneState v-if="missing" what="review" />
    <PEmpty v-else-if="failure && !job" title="Could not load this review" tone="bad" icon="alert" class="pad">
      {{ failure }} ProtoNeo tries again every few seconds.
      <template #actions><PButton size="sm" :to="{ name: 'review-queue' }">Open papers</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!job || !run" :lines="8" class="pad" />
    <template v-else>
      <ChairBar :run="run" />
      <p v-if="failure" class="banner bad" role="alert">{{ failure }}</p>
      <JobTabs
        :tab="tab"
        :job="job"
        :run="run"
        :active-report="activeReport"
        :starting="starting"
        @status="refresh"
        @pick="activeReport = $event"
        @build="build"
        @watch="tab = 'panel'"
        @sheet="showSheet"
      />
      <FormExportDialog v-if="exporting" :job="job" :program-id="job.programId" @close="exporting = false" />
    </template>
  </PPage>
</template>

<style scoped>
/* The paper takes the screen under the header and scrolls inside its own panes. */
.on-paper {
  flex: none;
  height: calc(100dvh - var(--pn-drive-h));
}

/* Every view starts at the route's edge, not a gap under it. */
.pn-page :deep(> .head:has(.route) + .body) {
  padding-top: 0;
}

.on-paper :deep(> .body) {
  display: flex;
  flex-direction: column;
  overflow: auto;
}


/* The header is calm: what the review is, the paper's whole title under it,
   and your move set beside them. The title wraps; it is never cut. */
.job :deep(> .head .row) {
  align-items: center;
  gap: var(--pn-space-5);
}

.job :deep(> .head .titles) {
  --fact-h: calc(var(--pn-text-xs) * 1.5);
  --line-h: calc(var(--pn-text-lg) * 1.08 * 1.22);

  justify-content: center;
  gap: 3px;
  /* Two lines of title are held whatever the paper is called, so the header
     keeps its height while the review and its typeface arrive. */
  min-height: calc(var(--fact-h) + 3px + 2 * var(--line-h));
}

.facts {
  display: flex;
  align-items: center;
  column-gap: var(--pn-space-3);
  min-width: 0;
  overflow: hidden;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  letter-spacing: 0.012em;
  line-height: 1.5;
  white-space: nowrap;
}

.facts > * + *::before {
  content: '·';
  margin-right: var(--pn-space-3);
  color: var(--pn-text-faint);
}

.facts .program {
  color: var(--pn-text);
  font-weight: 600;
}

.paper-title {
  max-width: 62ch;
  color: var(--pn-text);
  font-size: calc(var(--pn-text-lg) * 1.08);
  text-wrap: pretty;
  overflow-wrap: anywhere;
}

/* Until the review is read its title is held unseen. */
.paper-title.waiting {
  color: transparent;
}

/* The route's own line, held while the review is read. */
.route-wait {
  height: 44px;
}

/* A phone stacks them: the facts, the title, then the move across the width. */
@media (max-width: 700px) {
  :deep(> .head) {
    padding-block: var(--pn-space-2) 0;
    gap: var(--pn-space-1);
  }

  .job :deep(> .head .row) {
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--pn-space-2);
  }

  .job :deep(> .head .titles) {
    --line-h: calc(var(--pn-text-md) * 1.25);

    flex: 1 1 calc(100% - 38px);
    justify-content: flex-start;
    /* A paper's title runs to three lines across a phone; they are held. */
    min-height: calc(var(--fact-h) + 3px + 3 * var(--line-h));
  }

  .job :deep(> .head .actions) {
    flex: 1 1 100%;
  }

  .facts .more {
    display: none;
  }

  .paper-title {
    font-size: var(--pn-text-md);
    line-height: 1.25;
  }
}

.pad {
  margin: 32px 40px;
}

.banner {
  margin: 16px 40px 0;
  padding: 12px 16px;
  font-size: var(--pn-text-sm);
}

@media (max-width: 700px) {
  .pad {
    margin: 24px 20px;
  }

  .banner {
    margin: 12px 20px 0;
  }
}

.banner.bad {
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
  border: 1px solid var(--pn-danger);
}
</style>
