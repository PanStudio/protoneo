<script setup lang="ts">
// Start a review: the program first, then the submission uploaded under it and
// checked for compliance, your role, and the panel it will run on. Sources
// already in the library can still be reviewed without the check. Draft programs cannot launch until confirmed.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useRunsStore } from '../../../kernel/stores/runs'
import { useSourcesStore } from '../../../kernel/stores/sources'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import { ROLES, type Casting, type GateId, type JobRole, type PaperAnalysis } from '../api'
import ChairOptions from '../chair/ChairOptions.vue'
import { kindLabel } from '../format'
import SubmissionIntake from '../intake/SubmissionIntake.vue'
import { analysisOpen, failedChecks, intakeState, type SubmissionView } from '../intake/submissions'
import { useReviewStore } from '../store'
import CastingPreview from './CastingPreview.vue'
import LaunchSummary from './LaunchSummary.vue'
import LibraryPicker from './LibraryPicker.vue'
import PanelCount from './PanelCount.vue'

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
const choosingProgram = ref(!programId.value)
const role = ref<JobRole>('author')
const title = ref('')
const panels = ref(1)
const chair = ref(true)
const gates = ref<GateId[]>(['assessments'])
const analysis = shallowRef<PaperAnalysis | null>(null)
const skipAnalysis = ref(false)
const casting = shallowRef<Casting | null>(null)
const castingError = ref<string | null>(null)
const castingLoading = ref(false)
const launching = ref(false)
const failure = ref<string | null>(null)

const restoreId = typeof route.query.submission === 'string' ? route.query.submission : null
const program = computed(() => review.programs.find((p) => p.programId === programId.value) ?? null)
const draft = computed(() => program.value?.status === 'draft')
const chosen = computed(() => sources.items.filter((s) => sourceIds.value.includes(s.sourceId)))
const ready = computed(() => !!submission.value && intakeState(submission.value).kind === 'ready' && submission.value.submission.program_id === programId.value)
const count = computed(() => (mode.value === 'library' ? chosen.value.length : 1))

const blocker = computed(() => {
  if (!program.value) return 'Choose a program.'
  if (draft.value) return 'This program is a draft. Confirm it on its page before a review can start.'
  if (mode.value === 'upload' && !ready.value) return 'Upload the submission and let the compliance check finish.'
  if (mode.value === 'library' && !chosen.value.length) return 'Choose at least one uploaded source.'
  if (!casting.value) return 'The panel for this program is not available.'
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
  async (id, _, onCleanup) => {
    let active = true
    onCleanup(() => { active = false })
    casting.value = null
    castingError.value = null
    if (!id) return
    castingLoading.value = true
    try {
      const next = await review.casting(id)
      if (active) casting.value = next
    } catch (cause) {
      if (active) castingError.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
    } finally {
      if (active) castingLoading.value = false
    }
  },
  { immediate: true },
)

async function start(): Promise<void> {
  if (blocker.value || analysisHold.value || launching.value) return
  await launch()
}

async function launch(): Promise<void> {
  launching.value = true
  failure.value = null
  const base = { programId: programId.value, role: role.value, panels: panels.value, chair: chaired.value, gates: chaired.value ? gates.value : [] }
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
  <PPage title="Add papers" :crumbs="[{ label: 'Papers', to: '/review' }]">
    <PEmpty v-if="review.error" title="Could not load programs" tone="bad">{{ review.error.message }}<template #actions><PButton @click="review.loadPrograms()">Reload programs</PButton></template></PEmpty>
    <div class="launch">
      <div class="steps">
        <section class="step">
          <h2><span class="n">1</span>Program</h2>
          <div v-if="program && !choosingProgram" class="chosen-program">
            <div class="col"><b>{{ program.name }}</b><span class="pn-faint">{{ program.criteria }} criteria · {{ program.panel }} seats</span></div>
            <PButton size="sm" @click="choosingProgram = true">Change program</PButton>
          </div>
          <div v-else class="programs">
            <label v-for="p in review.programs" :key="p.programId" :class="['pn-choice', { 'is-selected': programId === p.programId }]">
              <input v-model="programId" type="radio" :value="p.programId" name="program" @change="choosingProgram = false" />
              <span class="col">
                <b>{{ p.name }} <PBadge v-if="p.status === 'draft'" tone="warn" mono>Draft</PBadge></b>
                <span class="pn-faint">{{ kindLabel(p.kind) }} · {{ p.criteria }} criteria · {{ p.panel }} seats</span>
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
          :count="count" :panels="panels" :chair="chairLine" :default-title="defaultTitle" :blocker="blocker" :analysis-hold="analysisHold" :notes="notes" :failure="failure" :launching="launching" @start="start" @skip-analysis="skipAnalysis = true"
        />
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
/* Four steps down a numbered spine; your choices ride alongside as a slip. */
.launch {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 372px;
  gap: var(--pn-space-7);
  align-items: start;
  padding-top: var(--pn-space-3);
}

.steps {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.step {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: 0 0 var(--pn-space-7) 52px;
}

.step::before {
  content: '';
  position: absolute;
  top: 38px;
  bottom: 6px;
  left: 15.5px;
  width: 1px;
  background: var(--pn-border);
}

.step:last-child {
  padding-bottom: 0;
}

.step:last-child::before {
  display: none;
}

h2 {
  display: flex;
  align-items: center;
  min-height: 32px;
  font-size: var(--pn-text-lg);
}

.n {
  position: absolute;
  top: 0;
  left: 0;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 1px solid var(--pn-text);
  border-radius: 50%;
  background: var(--pn-bg);
  color: var(--pn-text);
  font: 500 13px var(--pn-font-mono);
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
  padding: 10px 14px;
  font-size: var(--pn-text-sm);
  border-radius: var(--pn-radius);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
}

.summary {
  position: sticky;
  top: var(--pn-space-5);
}
.chosen-program { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px var(--pn-space-4); border: 1px solid var(--pn-border); border-radius: var(--pn-radius-md); background: var(--pn-surface); }

@media (max-width: 1000px) {
  .launch {
    grid-template-columns: minmax(0, 1fr);
  }

  .summary {
    position: static;
  }
}
@media (max-width: 600px) {
  .programs, .roles, .modes { grid-template-columns: minmax(0, 1fr); }
  .step { padding-left: 0; }
  .step::before { display: none; }
  .n { position: static; margin-right: 10px; width: 28px; height: 28px; }
  .chosen-program { flex-wrap: wrap; }
}
</style>
