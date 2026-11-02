<script setup lang="ts">
// One review: the paper with the panel's work on it, the reports, the deliberation
// behind them, the record explorer, and the panel to question. Report events on
// the run stream refresh the job; a slow poll covers a dropped stream.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import { stopReasonText } from '../../kernel/run/display'
import { useAppsStore } from '../../kernel/stores/apps'
import { useRunStore, type RunStore } from '../../kernel/stores/run'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PTabs from '../../kernel/ui/PTabs.vue'
import { formatDuration, formatWhen } from '../../kernel/ui/status'
import type { Job } from './api'
import ChairBar from './chair/ChairBar.vue'
import FormExportDialog from './export/FormExportDialog.vue'
import JobTabs from './JobTabs.vue'
import { jobStatus, roleLabel } from './format'
import { useReviewStore } from './store'

const props = defineProps<{ jobId: string }>()
const review = useReviewStore()
const apps = useAppsStore()
// The handoff to Write is a link by path; review never imports another app.
const writeServed = computed(() => apps.nav.some((a) => a.name === 'write'))
const route = useRoute()
const router = useRouter()

const job = shallowRef<Job | null>(null)
const run = shallowRef<RunStore | null>(null)
const failure = ref<string | null>(null)
const starting = ref<string | null>(null)
const exporting = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

const state = computed(() => (job.value ? jobStatus(job.value) : null))
const building = computed(() => !!job.value && (job.value.status === 'reporting' || job.value.reports.some((r) => r.status === 'building')))
const settled = computed(() => !!state.value && !building.value && ['completed', 'failed', 'cancelled'].includes(job.value?.runStatus ?? ''))
const tab = computed({
  get: () => (typeof route.query.tab === 'string' ? route.query.tab : 'paper'),
  set: (id: string) => void router.replace({ query: { ...route.query, tab: id } }),
})
const activeReport = computed({
  get: () => (typeof route.query.report === 'string' ? route.query.report : job.value?.reportTemplate ?? null),
  set: (id: string | null) => void router.replace({ query: { ...route.query, tab: 'report', report: id ?? undefined } }),
})
const program = computed(() => review.programs.find((p) => p.programId === job.value?.programId) ?? null)
const canExport = computed(() => !!program.value?.hasForm && job.value?.runStatus === 'completed')
const programName = computed(() => program.value?.name ?? job.value?.programId ?? '')
const wall = computed(() => Number(run.value?.run?.usage.wall_seconds))

async function refresh(): Promise<void> {
  if (timer) clearTimeout(timer)
  try {
    job.value = await review.getJob(props.jobId)
    failure.value = null
    if (!run.value || run.value.runId !== job.value.runId) {
      run.value?.detach()
      run.value = useRunStore(job.value.runId)
      run.value.attach()
    }
  } catch (cause) {
    failure.value = cause instanceof ApiError ? cause.message : String(cause)
  }
  if (!settled.value) timer = setTimeout(() => void refresh(), building.value ? 8000 : 3000)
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

watch(() => props.jobId, () => void refresh(), { immediate: true })
if (!review.programs.length) void review.loadPrograms()
onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
  run.value?.detach()
})
</script>

<template>
  <PPage :class="{ 'on-paper': tab === 'paper' }" :crumbs="[{ label: 'Reviews', to: '/review' }, { label: programName }]" :title="job?.title ?? 'Review'" wide flush>
    <template v-if="job" #meta>
      <PStatus :status="state!.status" :label="state!.label" />
      <span>{{ roleLabel(job.role) }}</span>
      <span v-if="run?.participants.length">{{ run.participants.length }} participants</span>
      <span v-if="Number.isFinite(wall) && wall > 0">{{ formatDuration(wall) }}</span>
      <span>{{ formatWhen(job.createdAt) }}</span>
      <span v-if="job.stopReason" class="pn-faint">{{ stopReasonText(job.stopReason) }}</span>
    </template>
    <template v-if="job" #actions>
      <PButton v-if="job.ensembleId" icon="scale" :to="{ name: 'ensemble', params: { ensembleId: job.ensembleId } }">Panel agreement</PButton>
      <PButton v-if="canExport" icon="export" @click="exporting = true">Fill venue form</PButton>
      <PButton v-if="writeServed && job.report?.status === 'completed'" icon="edit" :to="{ path: '/write/new', query: { reviewRunId: job.runId } }">
        Revise with Write
      </PButton>
      <PButton class="ask-action" icon="chat" @click="tab = 'ask'">Ask the panel</PButton>
    </template>
    <template v-if="job" #tabs>
      <PTabs
        v-model="tab"
        label="Review views"
        :tabs="[
          { id: 'paper', label: 'Paper' },
          { id: 'report', label: 'Report' },
          { id: 'run', label: 'Deliberation' },
          { id: 'record', label: 'Record' },
          { id: 'ask', label: 'Ask the panel' },
        ]"
      />
    </template>

    <PEmpty v-if="failure && !job" title="Could not load this review" tone="bad" icon="alert" class="pad">{{ failure }}</PEmpty>
    <PSkeleton v-else-if="!job || !run" :lines="8" class="pad" />
    <template v-else>
      <ChairBar :run="run" />
      <p v-if="failure" class="banner bad" role="alert">{{ failure }}</p>
      <p v-if="job.runError" class="banner bad" role="alert">The run failed: {{ job.runError }}</p>
      <JobTabs
        :tab="tab"
        :job="job"
        :run="run"
        :active-report="activeReport"
        :starting="starting"
        @status="refresh"
        @pick="activeReport = $event"
        @build="build"
        @watch="tab = 'run'"
      />
      <FormExportDialog v-if="exporting" :job="job" :program-id="job.programId" @close="exporting = false" />
    </template>
  </PPage>
</template>

<style scoped>
/* The paper takes the screen under the header and scrolls inside its own panes. */
.on-paper {
  flex: none;
  height: 100dvh;
}

.on-paper :deep(> .body) {
  display: flex;
  flex-direction: column;
  overflow: auto;
}

@media (max-width: 900px) {
  .on-paper {
    height: calc(100dvh - 56px);
  }
}

/* A phone keeps its height for the document. */
@media (max-width: 700px) {
  .on-paper :deep(> .head) {
    padding-block: var(--pn-space-2);
    gap: var(--pn-space-1);
  }

  .on-paper :deep(> .head .title) {
    font-size: var(--pn-text-md);
  }

  .on-paper :deep(> .head .meta),
  .on-paper :deep(> .head .crumbs),
  .on-paper .ask-action {
    display: none;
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
