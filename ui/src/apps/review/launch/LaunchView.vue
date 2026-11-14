<script setup lang="ts">
// Start a review, a path of three steps the human walks: what the panel reads
// (the program, then the submission uploaded under it and checked for
// compliance, or sources already in the library without the check), how the
// panel works for you, and the cast with what it costs. The start bar beside
// them turns to ink once nothing blocks it. Draft programs cannot launch until confirmed.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useAiTextStore } from '../../../kernel/reading/aitext'
import type { AiTextReport } from '../../../kernel/reading/types'
import { useRunsStore } from '../../../kernel/stores/runs'
import { useSourcesStore } from '../../../kernel/stores/sources'
import { useSystemStore } from '../../../kernel/stores/system'
import { useShortcutsStore } from '../../../kernel/shell/shortcuts'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PPage from '../../../kernel/ui/PPage.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PStepHead from '../../../kernel/ui/PStepHead.vue'
import { ROLES, type Casting, type GateId, type JobRole, type PaperAnalysis } from '../api'
import ChairOptions from '../chair/ChairOptions.vue'
import SubmissionIntake from '../intake/SubmissionIntake.vue'
import { aiSeatNote, analysisOpen, failedChecks, intakeState, type SubmissionView } from '../intake/submissions'
import { useReviewStore } from '../store'
import CastingPreview from './CastingPreview.vue'
import { castSignIn, seatPlaces } from './estimate'
import LaunchSummary from './LaunchSummary.vue'
import LibraryPicker from './LibraryPicker.vue'
import PanelCount from './PanelCount.vue'
import ProgramChoice from './ProgramChoice.vue'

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
const intake = computed(() => (mode.value === 'upload' && submission.value ? intakeState(submission.value) : null))
const ready = computed(() => !!submission.value && intakeState(submission.value).kind === 'ready' && submission.value.submission.program_id === programId.value)
const count = computed(() => (mode.value === 'library' ? chosen.value.length : 1))

// The first step that still needs you; null once the start bar can start.
const open = computed(() => {
  if (!program.value || draft.value) return 1
  if (mode.value === 'upload' ? !ready.value : !chosen.value.length) return 1
  return casting.value ? null : 3
})
const castStatus = computed(() => (castingLoading.value ? 'Loading the cast' : castingError.value ? 'Not available' : casting.value ? 'Ready' : null))

const system = useSystemStore()
const signIn = computed(() => castSignIn(casting.value, system.subscriptions))
const blocker = computed(() => {
  if (!program.value) return 'Choose a program.'
  if (draft.value) return 'This program is a draft. Confirm it on its page before a review can start.'
  if (intake.value?.kind === 'failed') return `${intake.value.files.map((f) => f.title).join(', ')} could not be read. Replace ${intake.value.files.length === 1 ? 'it' : 'them'}, then check again.`
  if (mode.value === 'upload' && !ready.value) return 'Upload the submission and let the compliance check finish.'
  if (mode.value === 'library' && !chosen.value.length) return 'Choose at least one uploaded source.'
  if (!casting.value) return 'The panel for this program is not available.'
  return signIn.value?.line ?? null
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

// Reading the paper in is machine work, though not a run: the drive bar counts it while this page watches.
const reading = computed(() => (intake.value?.kind === 'parsing' || (intake.value && analysisOpen(analysis.value)) ? `Reading ${submission.value!.submission.title}` : null))
let readingSince = ''
watch(reading, (title) => {
  if (!title) {
    readingSince = ''
    return runs.release('intake')
  }
  readingSince ||= new Date().toISOString()
  const query = { program: programId.value, submission: submission.value?.submission.submission_id }
  runs.hold({ id: 'intake', title, since: readingSince, to: router.resolve({ name: 'review-new', query }).fullPath })
})

const summaryLine = computed(() => {
  if (mode.value === 'upload') {
    const s = submission.value
    return s ? `${s.submission.title} (${s.sources.length} ${s.sources.length === 1 ? 'file' : 'files'})` : 'Not uploaded yet'
  }
  return chosen.value.length === 0 ? 'None chosen' : chosen.value.length === 1 ? chosen.value[0]!.title : `${chosen.value.length} files, one review each`
})
const defaultTitle = computed(() => (mode.value === 'upload' ? (submission.value?.submission.title ?? null) : chosen.value.length === 1 ? chosen.value[0]!.title : null))
// The papers' AI-text estimates, read for the note beside the cloud seats; computed at parse, so a read is cheap.
const aiReports = shallowRef<AiTextReport[]>([])
const launchSources = computed(() => (mode.value === 'upload' ? (ready.value ? submission.value!.submission.source_ids : []) : sourceIds.value))
watch(launchSources, async (ids) => {
  const reports = await Promise.all(ids.map((id) => useAiTextStore(id).load()))
  if (ids === launchSources.value) aiReports.value = reports.filter((r): r is AiTextReport => !!r)
}, { immediate: true })
const aiNote = computed(() => (launchSources.value.length ? aiSeatNote(aiReports.value, seatPlaces(casting.value).cloud.length) : null))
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
  if (role.value === 'reviewer' && program.value && !program.value.hasForm) out.push(`${program.value.name} has no review form, so there is no form to fill or sign: the panel writes its report for you to read. For a venue's form, choose a program that has one.`)
  return out
})

// Experts start from the keyboard once every step is set.
const shortcuts = useShortcutsStore()
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
let unregister: (() => void) | null = null
onMounted(() => {
  void review.loadPrograms()
  if (runs.status === 'idle') void runs.load({})
  if (system.status === 'idle') void system.load()
  unregister = shortcuts.register({ id: 'review-launch-start', keys: 'mod+enter', display: `${mod}+Enter`, label: 'Start the panel', group: 'Add papers', allowInInputs: true, run: () => void start() })
})
onBeforeUnmount(() => {
  unregister?.()
  runs.release('intake')
})

// Keep the program and submission in the URL so a finding opened in the
// source viewer can come back to the same launch state.
watch([programId, () => submission.value?.submission.submission_id], ([pid, sid]) => {
  const query = { ...route.query, program: pid || undefined, submission: sid || undefined }
  if (query.program !== route.query.program || query.submission !== route.query.submission) void router.replace({ query })
})

watch(() => submission.value?.submission.submission_id, () => (skipAnalysis.value = false))

// The role picks the report, and so who writes and audits it; a new role keeps the cast in view while it reloads.
watch(
  [programId, role],
  async ([id, r], prev, onCleanup) => {
    let active = true
    onCleanup(() => { active = false })
    if (id !== prev?.[0]) casting.value = null
    castingError.value = null
    if (!id) return
    castingLoading.value = !casting.value
    try {
      const next = await review.casting(id, r)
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
    <template #meta>Three steps, then you start the panel. Nothing runs before you do, and the defaults suit a first review.</template>
    <PEmpty v-if="review.error" title="Could not load programs" tone="bad" :retry="() => review.loadPrograms()" retry-label="Reload programs">{{ review.error.message }}</PEmpty>
    <div class="frame">
      <div class="launch">
        <ol class="guide">
          <li id="launch-input" class="step">
            <PStepHead title="Choose what the panel reads" :step="1" :of="3" :status="open !== 1 ? 'Done' : reading ? 'Reading' : 'Waiting on you'">
              The program sets the criteria and who sits on the panel. The submission is what they read; a new upload is checked against the program's rules first.
            </PStepHead>
            <div class="body">
              <section class="part" aria-labelledby="launch-program">
                <h3 id="launch-program" class="pn-label">Program</h3>
                <ProgramChoice v-model="programId" v-model:choosing="choosingProgram" :programs="review.programs" />
              </section>
              <section class="part" aria-labelledby="launch-source">
                <h3 id="launch-source" class="pn-label">Submission</h3>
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
            </div>
          </li>

          <li id="launch-panel" class="step">
            <PStepHead title="Choose how the panel works for you" :step="2" :of="3" status="Optional">
              Your role sets what the panel writes for you. One panel, chaired by you with one stop, is the usual start; change these only when you need to.
            </PStepHead>
            <div class="body">
              <fieldset class="part">
                <legend class="pn-label">Your role</legend>
                <div class="roles">
                  <label v-for="r in ROLES" :key="r.id" :class="['pn-choice', 'role', { 'is-selected': role === r.id }]">
                    <input v-model="role" type="radio" :value="r.id" name="role" @change="rolePicked = true" />
                    <span class="col"><b>{{ r.label }}</b><span class="pn-faint">{{ r.hint }}</span></span>
                  </label>
                </div>
              </fieldset>
              <div class="part"><PanelCount v-model="panels" /></div>
              <div class="part"><ChairOptions v-model:chair="chair" v-model:gates="gates" :panels="panels" /></div>
            </div>
          </li>

          <li id="launch-cast" class="step">
            <PStepHead title="Check the cast and the cost" :step="3" :of="3" :status="castStatus">
              The seats below read and debate the submission. Local seats run on your own nodes; a cloud seat sends the text to its provider.
            </PStepHead>
            <div class="body">
              <p v-if="!programId" class="pn-faint">Choose a program in step 1 to see who sits on the panel and on which models.</p>
              <CastingPreview v-else :casting="casting" :error="castingError" :loading="castingLoading" :ai-note="aiNote" :signing="signIn?.seats ?? []" />
            </div>
          </li>
        </ol>

        <LaunchSummary
          v-model:title="title" class="side" :submission="summaryLine" :program="program?.name ?? 'None chosen'" :role="ROLES.find((r) => r.id === role)?.label ?? role"
          :count="count" :panels="panels" :chair="chairLine" :default-title="defaultTitle" :blocker="blocker" :analysis-hold="analysisHold" :notes="notes" :failure="failure" :launching="launching"
          :casting="casting" :open="open" :fix="signIn && blocker === signIn.line ? { label: 'Open subscriptions', to: '/settings/subscriptions' } : null" @start="start" @skip-analysis="skipAnalysis = true"
        />
      </div>
    </div>
  </PPage>
</template>

<style scoped>
/* Three steps of yours under strong rules; your choices and the start bar ride beside them. */
.frame {
  container: launch / inline-size;
}

.launch {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: var(--pn-space-7);
  align-items: start;
}

.guide {
  display: flex;
  flex-direction: column;
  min-width: 0;
  margin: 0;
  padding: 0;
  list-style: none;
}

.step {
  padding: var(--pn-space-5) 0 var(--pn-space-7);
  border-top: 1px solid var(--pn-border-strong);
  scroll-margin-top: calc(var(--pn-above, 0px) + var(--pn-space-4));
}

.step:last-child {
  padding-bottom: 0;
}

.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  margin-top: var(--pn-space-5);
}

.part {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.part > legend {
  margin-bottom: var(--pn-space-3);
  padding: 0;
}

.modes,
.roles {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: var(--pn-space-3);
}

.roles {
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: var(--pn-space-2);
}

.role {
  padding-block: var(--pn-space-2);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--pn-text-sm);
}

.col b {
  font-size: var(--pn-text-md);
}

.side {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-5));
}

@container launch (max-width: 900px) {
  .launch {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-6);
  }

  .side {
    position: static;
  }
}

@container launch (max-width: 520px) {
  .modes,
  .roles {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
