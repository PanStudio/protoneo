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
import { expectPdf } from '../../kernel/source/pdf'
import { useAppsStore } from '../../kernel/stores/apps'
import { useRunStore, type RunStore } from '../../kernel/stores/run'
import { useSourceStore } from '../../kernel/stores/source'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import type { Job } from './api'
import ChairBar from './chair/ChairBar.vue'
import { phaseRail } from './chair/model'
import DeskMove from './desk/DeskMove.vue'
import DeskRoute from './desk/DeskRoute.vue'
import JobFacts from './desk/JobFacts.vue'
import { deskMove, routeLegs } from './desk/route'
import { jobStages, nextAction } from './desk/stages'
import { useJob } from './desk/useJob'
import GoneState from './GoneState.vue'
import JobTabs from './JobTabs.vue'
import { reportExported } from './report/exported'
import { useReviewStore } from './store'
import { toWorksheet } from './worksheet/api'

const FormExportDialog = defineAsyncComponent(() => import('./export/FormExportDialog.vue'))

const props = defineProps<{ jobId: string }>()
const review = useReviewStore()
const apps = useAppsStore()
// The handoff to Write is a link by path; review never imports another app.
const writeServed = computed(() => apps.nav.some((a) => a.name === 'write'))
const route = useRoute()
const router = useRouter()
const { api } = useKernelServices()

const run = shallowRef<RunStore | null>(null)
const starting = ref<string | null>(null)
const exporting = ref(false)
const { job, failure, missing, sheet, sheetRead, building, settled, refresh, heard, showSheet } = useJob(
  () => props.jobId,
  {
    job: (id) => review.getJob(id),
    worksheet: async (id) => toWorksheet(await api.get('/api/v1/apps/review/jobs/{job_id}/worksheet', { path: { job_id: id } })),
  },
  { loaded: warm, reset: forgetRun },
)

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
// The route says whose move it is, so it waits for the run's turns and the review
// form; read without them it would claim every step done before the form is, or
// a finished panel skipped. A run with no turns at all is known once it has landed.
const turnsIn = computed(() => !!run.value && run.value.status === 'ready' && Object.keys(run.value.feed.turns).length > 0)
const routeKnown = computed(() => !!job.value && sheetRead.value && (!run.value || turnsIn.value || run.value.landed))
const stopped = computed(() => (job.value && ['failed', 'cancelled'].includes(job.value.runStatus ?? '') ? (job.value.runError ?? (job.value.stopReason ? stopReasonText(job.value.stopReason) : 'It ended before the last step.')) : null))
const legs = computed(() => routeLegs(stages.value, docTab.value, run.value?.ledger.length ?? 0))
const move = computed(() => deskMove({ stages: stages.value, next: next.value, tab: tab.value, live: !settled.value, stopped: stopped.value }))
const activeReport = computed({
  get: () => (typeof route.query.report === 'string' ? route.query.report : job.value?.reportTemplate ?? null),
  set: (id: string | null) => void router.replace({ query: { ...route.query, tab: docTab.value, report: id ?? undefined } }),
})
// The reviewer completes the form on the Review tab; other roles keep the one-off fill.
// The job names its run's program and whether it has a form, which is the one export fills.
const canExport = computed(() => !reviewer.value && !!job.value?.hasForm && job.value?.runStatus === 'completed')
const programName = computed(() => job.value?.programName || job.value?.programId || '')

function forgetRun(): void {
  run.value?.detach()
  run.value = null
}

// Each read warms the paper for the paper view and follows the job's run.
function warm(next: Job): void {
  if (tab.value === 'paper' && next.sourceIds[0]) {
    const src = useSourceStore(next.sourceIds[0])
    void src.load()
    void src.loadStructure()
  }
  if (!run.value || run.value.runId !== next.runId) {
    run.value?.detach()
    run.value = useRunStore(next.runId)
    run.value.attach()
  }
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
watch(reportEvents, (n, before) => n > before && heard())

if (tab.value === 'paper') {
  void import('./desk/ReviewDesk.vue')
  expectPdf()
}
onBeforeUnmount(() => run.value?.detach())
</script>

<template>
  <PPage :class="['job', { 'on-paper': tab === 'paper' || tab === 'review' || tab === 'report' }]" :crumbs="[{ label: 'Reviews', to: '/review' }, { label: programName }]" wide flush compact>
    <template #title>
      <JobFacts :job="job" :run="run" :program="programName" />
      <h1 :class="['paper-title', 'pn-source-title', { waiting: !job && !failure }]">{{ job?.title ?? (failure ? 'Review' : '') }}</h1>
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
      <p v-if="!job.lineupPinned" class="banner">
        This review started before reviews kept their lineup, so its writer and judge come from the lineup in use now<template v-if="job.lineup">, <span class="pn-mono">{{ job.lineup }}</span></template>, which may not be the one its panel ran on.
      </p>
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

/* The header measures itself. With room, the move takes two fifths of it, enough
   to say why beside the button; without, it drops under the title across the width. */
.job :deep(> .head) {
  --desk-move-w: clamp(380px, 40cqi, 440px);

  container: job-head / inline-size;
}

.job :deep(> .head .titles) {
  --fact-h: calc(var(--pn-text-xs) * 1.5);
  --line-h: calc(var(--pn-text-lg) * 1.08 * 1.22);
  --title-lines: 2;

  /* Hung from the top, the facts sit level with the move's eyebrow and the title
     with its title; a title shorter than the lines held for it leaves room below
     rather than dropping into the middle once it is read. */
  justify-content: flex-start;
  gap: 3px;
  /* A paper's title is held at the lines it most often takes at this width,
     so the header keeps its height while the review and its typeface arrive. */
  min-height: calc(var(--fact-h) + 3px + var(--title-lines) * var(--line-h));
}

/* Beside the move, a column this narrow sets most titles in three lines, and the
   move's narrower why may take the third line their height leaves it. From
   1090px the move has room for its why in two lines and the title column sets
   most titles in two, so a laptop keeps that line for the paper. */
@container job-head (min-width: 880px) and (max-width: 1089px) {
  .job :deep(> .head .titles) {
    --title-lines: 3;
  }

  .job :deep(> .head .row) {
    --desk-why-lines: 3;
  }
}

@container job-head (max-width: 879px) {
  .job :deep(> .head .row) {
    --desk-move-w: 100%;

    flex-wrap: wrap;
    gap: var(--pn-space-3) var(--pn-space-2);
  }

  .job :deep(> .head .titles) {
    flex: 1 1 calc(100% - 38px);
  }

  .job :deep(> .head .actions) {
    flex: 1 1 100%;
  }
}

.paper-title {
  max-width: 62ch;
  color: var(--pn-text);
  font-size: calc(var(--pn-text-lg) * 1.08);
  text-wrap: pretty;
  overflow-wrap: anywhere;
}

/* Until the review is read its title is an empty place at the lines kept for it,
   so the facts above it stay where the title will leave them. */
.paper-title.waiting {
  min-height: calc(var(--title-lines, 1) * var(--line-h, 1lh));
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
    align-items: flex-start;
    gap: var(--pn-space-2);
  }

  .job :deep(> .head .titles) {
    --line-h: calc(var(--pn-text-md) * 1.25);
    /* Across a phone a title runs to three lines. */
    --title-lines: 3;

    justify-content: flex-start;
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
