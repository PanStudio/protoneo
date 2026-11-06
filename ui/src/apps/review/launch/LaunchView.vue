<script setup lang="ts">
// Start a review: the program first, then the submission uploaded under it and
// checked for compliance, your role, and the panel it will run on. Sources
// already in the library can still be reviewed without the check. Venue
// programs used by a reviewer, or on cloud models, need the P-04
// acknowledgment first. Draft programs cannot launch until confirmed.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useRunsStore } from '../../../kernel/stores/runs'
import { useSourcesStore } from '../../../kernel/stores/sources'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import { needsPolicyAck, ROLES, type Casting, type GateId, type JobRole, type PaperAnalysis, type PolicyAck, type PolicyWarning } from '../api'
import ChairOptions from '../chair/ChairOptions.vue'
import { kindLabel } from '../format'
import SubmissionIntake from '../intake/SubmissionIntake.vue'
import { analysisOpen, failedChecks, intakeState, type SubmissionView } from '../intake/submissions'
import { useReviewStore } from '../store'
import CastingPreview from './CastingPreview.vue'
import LaunchSummary from './LaunchSummary.vue'
import LibraryPicker from './LibraryPicker.vue'
import PanelCount from './PanelCount.vue'
import PolicyAckDialog from './PolicyAckDialog.vue'

const review = useReviewStore()
const sources = useSourcesStore()
const runs = useRunsStore()
const toasts = useToastsStore()
const router = useRouter()
const route = useRoute()

const mode = ref<'upload' | 'library'>('upload')
const submission = shallowRef<SubmissionView | null>(null)
const sourceIds = ref<string[]>([])
const programId = ref(typeof route.query.program === 'string' ? route.query.program : '')
const role = ref<JobRole>('author')
const title = ref('')
const panels = ref(1)
const chair = ref(true)
const gates = ref<GateId[]>(['assessments', 'cruxes'])
const analysis = shallowRef<PaperAnalysis | null>(null)
const skipAnalysis = ref(false)
const casting = shallowRef<Casting | null>(null)
const castingError = ref<string | null>(null)
const castingLoading = ref(false)
const warning = shallowRef<PolicyWarning | null>(null)
const launching = ref(false)
const failure = ref<string | null>(null)

const restoreId = typeof route.query.submission === 'string' ? route.query.submission : null
const program = computed(() => review.programs.find((p) => p.programId === programId.value) ?? null)
const draft = computed(() => program.value?.status === 'draft')
const chosen = computed(() => sources.items.filter((s) => sourceIds.value.includes(s.sourceId)))
const ack = computed(() => needsPolicyAck(program.value, role.value, casting.value))
const castBlocked = computed(() => casting.value?.confidentiality === 'confidential' && casting.value.seats.some((s) => s.locality === 'cloud'))
const ready = computed(() => !!submission.value && intakeState(submission.value).kind === 'ready' && submission.value.submission.program_id === programId.value)
const count = computed(() => (mode.value === 'library' ? chosen.value.length : 1))

const blocker = computed(() => {
  if (!program.value) return 'Choose a program.'
  if (draft.value) return 'This program is a draft. Confirm it on its page before a review can start.'
  if (mode.value === 'upload' && !ready.value) return 'Upload the submission and let the compliance check finish.'
  if (mode.value === 'library' && !chosen.value.length) return 'Choose at least one uploaded source.'
  if (!casting.value) return 'The panel for this program is not available.'
  if (castBlocked.value) return 'The panel uses cloud models on a confidential program.'
  return null
})

// A program with a venue's offline review form is one you review for, so the role
// starts there; a role the reader picked stays picked.
const rolePicked = ref(false)
watch(program, (p) => {
  if (!rolePicked.value) role.value = p?.hasForm ? 'reviewer' : 'author'
}, { immediate: true })

const chaired = computed(() => chair.value && panels.value === 1)
const chairLine = computed(() => {
  if (panels.value > 1) return 'No chair on an ensemble'
  if (!chair.value) return 'No chair, runs to the end'
  const n = gates.value.length
  return n === 0 ? 'You, with no stops' : n === 1 ? 'You, with one stop' : `You, with ${n} stops`
})
const analysisHold = computed(() => mode.value === 'upload' && ready.value && !skipAnalysis.value && analysisOpen(analysis.value))

const summaryLine = computed(() => {
  if (mode.value === 'upload') {
    const s = submission.value
    return s ? `${s.submission.title} (${s.sources.length} ${s.sources.length === 1 ? 'file' : 'files'})` : 'Not uploaded yet'
  }
  return chosen.value.length === 0 ? 'None chosen' : chosen.value.length === 1 ? chosen.value[0]!.title : `${chosen.value.length} files, one review each`
})
const defaultTitle = computed(() => (mode.value === 'upload' ? (submission.value?.submission.title ?? null) : chosen.value.length === 1 ? chosen.value[0]!.title : null))
const notes = computed(() => {
  const failed = mode.value === 'upload' && ready.value ? failedChecks(submission.value!.compliance) : []
  const out: string[] = []
  if (failed.length) {
    const names = failed.length === 1 ? 'One compliance check' : `${failed.length} compliance checks`
    out.push(`${names} failed. You can still start the review; the panel will see the submission as it is.`)
  }
  if (mode.value === 'upload' && ready.value && analysis.value?.status === 'failed') {
    out.push('The analysis of this submission failed. You can retry it or start without it; panelists then have no claims map or graph to query.')
  }
  return out
})

onMounted(() => {
  void review.loadPrograms()
  if (runs.status === 'idle') void runs.load({})
})

// Keep the program and submission in the URL so a finding opened in the
// source viewer can come back to the same launch state.
watch([programId, () => submission.value?.submission.submission_id], ([pid, sid]) => {
  const query = { ...route.query, program: pid || undefined, submission: sid || undefined }
  if (query.program !== route.query.program || query.submission !== route.query.submission) void router.replace({ query })
})

watch(() => submission.value?.submission.submission_id, () => (skipAnalysis.value = false))

watch(
  programId,
  async (id) => {
    casting.value = null
    castingError.value = null
    if (!id) return
    castingLoading.value = true
    try {
      casting.value = await review.casting(id)
    } catch (cause) {
      castingError.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
    } finally {
      castingLoading.value = false
    }
  },
  { immediate: true },
)

async function start(): Promise<void> {
  if (blocker.value || analysisHold.value || launching.value) return
  if (ack.value.needed) {
    warning.value = await review.policyWarning()
    return
  }
  await launch()
}

async function launch(policyAck?: PolicyAck): Promise<void> {
  warning.value = null
  launching.value = true
  failure.value = null
  const base = { programId: programId.value, role: role.value, policyAck, panels: panels.value, chair: chaired.value, gates: chaired.value ? gates.value : [] }
  const named = title.value.trim() || undefined
  try {
    if (mode.value === 'upload') {
      const job = await review.launch({ ...base, sourceIds: [], submissionId: submission.value!.submission.submission_id, title: named })
      await router.push({ name: 'review-job', params: { jobId: job.jobId } })
      return
    }
    const ids = [...sourceIds.value]
    const jobs = []
    for (const id of ids) jobs.push(await review.launch({ ...base, sourceIds: [id], title: ids.length === 1 ? named : undefined }))
    if (jobs.length === 1) await router.push({ name: 'review-job', params: { jobId: jobs[0]!.jobId } })
    else {
      toasts.push(`Started ${jobs.length} reviews`, 'ok')
      await router.push({ name: 'review-list' })
    }
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    launching.value = false
  }
}
</script>

<template>
  <PPage title="New review" :crumbs="[{ label: 'Reviews', to: '/review' }]">
    <div class="launch">
      <div class="steps">
        <section class="step">
          <h2><span class="n">1</span>Program</h2>
          <div class="programs">
            <label v-for="p in review.programs" :key="p.programId" :class="['pn-choice', { 'is-selected': programId === p.programId }]">
              <input v-model="programId" type="radio" :value="p.programId" name="program" />
              <span class="col">
                <b>{{ p.name }} <PBadge v-if="p.status === 'draft'" tone="warn" mono>Draft</PBadge></b>
                <span class="pn-faint">{{ kindLabel(p.kind) }} · {{ p.criteria }} criteria · {{ p.panel }} seats · {{ p.confidentiality === 'confidential' ? 'local only' : 'cloud allowed' }}</span>
              </span>
            </label>
          </div>
          <p v-if="draft" class="warn">
            {{ program?.name }} is a draft import. Review its criteria and evidence, then confirm it
            <RouterLink :to="{ name: 'review-program', params: { programId } }">on its page</RouterLink>.
          </p>
        </section>

        <section class="step">
          <h2><span class="n">2</span>Submission</h2>
          <div class="modes" role="radiogroup" aria-label="Where the submission comes from">
            <label :class="['pn-choice', 'mode', { 'is-selected': mode === 'upload' }]">
              <input v-model="mode" type="radio" value="upload" name="mode" />
              <span class="col"><b>Upload new files</b><span class="pn-faint">Checked against the program's page limit, anonymity and reference rules first.</span></span>
            </label>
            <label :class="['pn-choice', 'mode', { 'is-selected': mode === 'library' }]">
              <input v-model="mode" type="radio" value="library" name="mode" />
              <span class="col"><b>Already uploaded</b><span class="pn-faint">Review sources from the library, without a compliance check.</span></span>
            </label>
          </div>
          <SubmissionIntake v-show="mode === 'upload'" v-model="submission" v-model:analysis="analysis" :program-id="programId" :program-name="program?.name ?? ''" :restore-id="restoreId" />
          <LibraryPicker v-if="mode === 'library'" v-model="sourceIds" />
        </section>

        <section class="step">
          <h2><span class="n">3</span>Your role</h2>
          <div class="roles">
            <label v-for="r in ROLES" :key="r.id" :class="['pn-choice', { 'is-selected': role === r.id }]">
              <input v-model="role" type="radio" :value="r.id" name="role" @change="rolePicked = true" />
              <span class="col"><b>{{ r.label }}</b><span class="pn-faint">{{ r.hint }}</span></span>
            </label>
          </div>
        </section>

        <section class="step">
          <h2><span class="n">4</span>Panel</h2>
          <p v-if="!programId" class="pn-faint">Choose a program to see who will review and on which models.</p>
          <CastingPreview v-else :casting="casting" :error="castingError" :loading="castingLoading" />
          <PanelCount v-model="panels" />
          <ChairOptions v-model:chair="chair" v-model:gates="gates" :panels="panels" />
        </section>
      </div>

      <aside class="summary">
        <LaunchSummary
          v-model:title="title" :submission="summaryLine" :program="program?.name ?? 'None chosen'" :role="ROLES.find((r) => r.id === role)?.label ?? role"
          :count="count" :panels="panels" :chair="chairLine" :default-title="defaultTitle" :blocker="blocker" :analysis-hold="analysisHold" :notes="notes" :failure="failure" :ack="ack.needed" :launching="launching" @start="start" @skip-analysis="skipAnalysis = true"
        />
      </aside>
    </div>
    <PolicyAckDialog v-if="warning" :warning="warning" :cloud="ack.cloud" @confirm="launch" @cancel="warning = null" />
  </PPage>
</template>

<style scoped>
.launch {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 40px;
  align-items: start;
}

.steps {
  display: flex;
  flex-direction: column;
  gap: 36px;
  min-width: 0;
}

.step {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

h2 {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-lg);
  padding-bottom: 8px;
  border-bottom: 2px solid var(--pn-text);
}

.n {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  background: var(--pn-text);
  color: var(--pn-on-strong);
  font: 600 var(--pn-text-xs) var(--pn-font-mono);
}

.programs,
.roles,
.modes {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 12px;
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--pn-text-sm);
}

.col b {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-md);
}

.warn {
  padding: 8px 12px;
  font-size: var(--pn-text-sm);
  border: 1px solid var(--pn-warn);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
}

.summary {
  position: sticky;
  top: 16px;
}

@media (max-width: 1000px) {
  .launch {
    grid-template-columns: minmax(0, 1fr);
  }

  .summary {
    position: static;
  }
}
</style>
