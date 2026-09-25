<script setup lang="ts">
// One review: the report beside its source, the deliberation behind it, the
// record explorer, and the panel to question. Polled until the report is
// settled; a report cut off by a server stop can be rebuilt.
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
const rebuilding = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

const state = computed(() => (job.value ? jobStatus(job.value) : null))
const settled = computed(() => !!state.value && !['running', 'building', 'queued', 'created', 'paused'].includes(state.value.status))
const tab = computed({
  get: () => (typeof route.query.tab === 'string' ? route.query.tab : job.value?.report ? 'report' : 'run'),
  set: (id: string) => void router.replace({ query: { tab: id } }),
})
const programName = computed(() => review.programs.find((p) => p.programId === job.value?.programId)?.name ?? job.value?.programId ?? '')
const wall = computed(() => Number(run.value?.run?.usage.wall_seconds))
// Rebuilding runs the report writer again (live inference), so it is offered
// only when the report failed or is incomplete.
const canRebuild = computed(
  () => job.value?.runStatus === 'completed' && settled.value && (!!job.value.reportError || job.value.report?.status === 'partial' || job.value.report?.status === 'failed'),
)

async function refresh(): Promise<void> {
  if (timer) clearTimeout(timer)
  try {
    job.value = await review.getJob(props.jobId)
    failure.value = null
    if (!run.value || run.value.runId !== job.value.runId) {
      run.value = useRunStore(job.value.runId)
      if (run.value.status === 'idle') void run.value.load()
    }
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

watch(() => props.jobId, () => void refresh(), { immediate: true })
if (!review.programs.length) void review.loadPrograms()
onBeforeUnmount(() => timer && clearTimeout(timer))
</script>

<template>
  <PPage :crumbs="[{ label: 'Reviews', to: '/review' }, { label: programName }]" :title="job?.title ?? 'Review'" wide flush>
    <template v-if="job" #meta>
      <PStatus :status="state!.status" :label="state!.label" />
      <span>{{ roleLabel(job.role) }}</span>
      <span v-if="run?.participants.length">{{ run.participants.length }} participants</span>
      <span v-if="Number.isFinite(wall) && wall > 0">{{ formatDuration(wall) }}</span>
      <span>{{ formatWhen(job.createdAt) }}</span>
      <span v-if="job.stopReason" class="pn-faint">{{ stopReasonText(job.stopReason) }}</span>
    </template>
    <template v-if="job" #actions>
      <PButton v-if="canRebuild" icon="refresh" :loading="rebuilding" @click="rebuild">Rebuild report</PButton>
      <PButton v-if="writeServed && job.report?.status === 'completed'" icon="edit" :to="{ path: '/write/new', query: { reviewRunId: job.runId } }">
        Revise with Write
      </PButton>
      <PButton icon="chat" @click="tab = 'ask'">Ask the panel</PButton>
    </template>
    <template v-if="job" #tabs>
      <PTabs
        v-model="tab"
        label="Review views"
        :tabs="[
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
      <p v-if="failure" class="banner bad" role="alert">{{ failure }}</p>
      <p v-if="job.runError" class="banner bad" role="alert">The run failed: {{ job.runError }}</p>
      <div v-if="tab === 'report' && !job.report" class="pad">
        <PEmpty v-if="job.reportError" title="The report could not be written" tone="bad" icon="alert">
          {{ job.reportError === 'interrupted' ? 'The server stopped while the report was being written.' : job.reportError }}
          The deliberation record is intact; rebuilding writes the report again from it.
          <template #actions><PButton variant="primary" icon="refresh" :loading="rebuilding" @click="rebuild">Rebuild report</PButton></template>
        </PEmpty>
        <PEmpty v-else-if="!settled" title="The panel is still deliberating" icon="runs">
          The report is written when the deliberation ends. Follow it live under Deliberation.
          <template #actions><PButton @click="tab = 'run'">Watch the deliberation</PButton></template>
        </PEmpty>
        <PEmpty v-else title="This review has no report" icon="document" />
      </div>
      <JobTabs v-else :tab="tab" :job="job" :run="run" @status="refresh" />
    </template>
  </PPage>
</template>

<style scoped>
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
