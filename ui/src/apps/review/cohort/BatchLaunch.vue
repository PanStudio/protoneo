<script setup lang="ts">
// Launch a batch: one program and role over every submission in a folder, as
// three steps of yours with the start bar beside them.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useShortcutsStore } from '../../../kernel/shell/shortcuts'
import { useRunsStore } from '../../../kernel/stores/runs'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PStepHead from '../../../kernel/ui/PStepHead.vue'
import { ROLES, type Casting, type JobRole } from '../api'
import { useReviewStore } from '../store'
import CastingPreview from '../launch/CastingPreview.vue'
import ProgramChoice from '../launch/ProgramChoice.vue'
import BatchSummary from './BatchSummary.vue'
import FolderPicker from './FolderPicker.vue'
import { planItems } from './model'
import { useBatchStore } from './store'

const review = useReviewStore()
const batches = useBatchStore()
const router = useRouter()
const runs = useRunsStore()
const programId = ref('')
const choosingProgram = ref(true)
const role = ref<JobRole>('author')
const label = ref('')
const concurrency = ref(1)
const files = ref<{ file: File; path: string }[]>([])
const skipped = ref(0)
const casting = shallowRef<Casting | null>(null)
const castingError = ref<string | null>(null)
const castingLoading = ref(false)
const sending = ref(false)
const error = ref<string | null>(null)

const program = computed(() => review.programs.find((p) => p.programId === programId.value) ?? null)
const plan = computed(() => planItems(files.value.map((f) => f.path)))
const blocker = computed(() => {
  if (!program.value) return 'Choose a program.'
  if (program.value.status === 'draft') return 'Confirm this program on its page before starting a panel.'
  if (!casting.value) return 'The model routes for this program are not available yet.'
  if (!plan.value.length) return 'Choose a folder containing papers.'
  if (plan.value.some((i) => i.problem)) return 'Resolve the file grouping problems above before starting.'
  return null
})
const ready = computed(() => !blocker.value && !sending.value)
/** The first step that still needs you, or null when every step is set. */
const open = computed(() => {
  if (!program.value || program.value.status === 'draft') return 1
  if (!plan.value.length || plan.value.some((i) => i.problem)) return 2
  if (!casting.value) return 3
  return null
})
const papersLine = computed(() => (plan.value.length ? `${plan.value.length} from ${files.value.length} ${files.value.length === 1 ? 'file' : 'files'}` : 'No folder chosen'))

watch(programId, async (id, _, onCleanup) => {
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
    if (active) castingError.value = cause instanceof ApiError ? cause.detail ?? cause.message : String(cause)
  } finally {
    if (active) castingLoading.value = false
  }
})

async function start(): Promise<void> {
  if (!ready.value) return
  sending.value = true
  error.value = null
  try {
    const batch = await batches.launch({ programId: programId.value, role: role.value, label: label.value.trim(), concurrency: concurrency.value, files: files.value })
    void router.push({ name: 'review-batch', params: { batchId: batch.batchId } })
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    const errors = Array.isArray(cause.problem.errors) ? ` (${cause.problem.errors.join('; ')})` : ''
    error.value = `${cause.detail ?? cause.message}${errors}`
  } finally {
    sending.value = false
  }
}

const shortcuts = useShortcutsStore()
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
let unregister: (() => void) | null = null
onMounted(() => {
  if (!review.programs.length) void review.loadPrograms()
  if (runs.status === 'idle') void runs.load({})
  unregister = shortcuts.register({ id: 'review-batch-start', keys: 'mod+enter', display: `${mod}+Enter`, label: 'Start the batch', group: 'Start a batch', allowInInputs: true, run: () => void start() })
})
onBeforeUnmount(() => unregister?.())
</script>

<template>
  <PPage title="Start a batch" :crumbs="[{ label: 'Papers', to: '/review' }, { label: 'Batches', to: '/review/batches' }]">
    <template #meta>One program and one role over every paper in a folder. Three steps, then you start it; each paper gets its own panel.</template>
    <PEmpty v-if="review.error" title="Could not load programs" tone="bad">{{ review.error.message }}<template #actions><PButton @click="review.loadPrograms()">Reload programs</PButton></template></PEmpty>
    <form class="frame" @submit.prevent="start">
      <div class="launch">
        <ol class="guide">
          <li id="batch-program" class="step">
            <PStepHead title="Choose the program and your role" :step="1" :of="3" :status="open === 1 ? 'Waiting on you' : 'Done'">
              The program sets the criteria and who sits on each panel. Your role sets what every panel writes for you.
            </PStepHead>
            <div class="body">
              <section class="part" aria-labelledby="batch-program-h">
                <h3 id="batch-program-h" class="pn-label">Program</h3>
                <ProgramChoice v-model="programId" v-model:choosing="choosingProgram" :programs="review.programs" />
              </section>
              <fieldset class="part">
                <legend class="pn-label">Your role</legend>
                <div class="roles">
                  <label v-for="r in ROLES" :key="r.id" :class="['pn-choice', 'role', { 'is-selected': role === r.id }]">
                    <input v-model="role" type="radio" name="batch-role" :value="r.id" />
                    <span class="col"><b>{{ r.label }}</b><span class="pn-faint">{{ r.hint }}</span></span>
                  </label>
                </div>
              </fieldset>
            </div>
          </li>

          <li id="batch-papers" class="step">
            <PStepHead title="Choose the folder of papers" :step="2" :of="3" :status="open === 2 ? 'Waiting on you' : open === 1 ? 'Next' : 'Done'">
              Each paper in the folder becomes its own submission. You see exactly what will be sent, and what is left out, before anything goes.
            </PStepHead>
            <div class="body">
              <FolderPicker v-model="files" v-model:skipped="skipped" />
            </div>
          </li>

          <li id="batch-pace" class="step">
            <PStepHead title="Set the pace and check the cast" :step="3" :of="3" :status="open === 3 ? 'Waiting on you' : open ? 'Next' : 'Done'">
              How many papers run at once, and the seats that read each one. Local seats run on your own nodes; a cloud seat sends the text to its provider.
            </PStepHead>
            <div class="body">
              <div class="part">
                <span id="batch-pace-h" class="pn-label">Reviews at a time</span>
                <div class="pn-seg pace" role="radiogroup" aria-labelledby="batch-pace-h">
                  <label v-for="n in 4" :key="n" :class="{ on: concurrency === n }">
                    <input v-model.number="concurrency" type="radio" name="batch-pace" :value="n" />
                    {{ n }}
                  </label>
                </div>
                <p class="pn-faint note">More at once finishes sooner but loads the model servers harder. Local fleets do best with 1 or 2.</p>
              </div>
              <p v-if="!programId" class="pn-faint">Choose a program in step 1 to see who sits on each panel and on which models.</p>
              <CastingPreview v-else :casting="casting" :loading="castingLoading" :error="castingError" />
            </div>
          </li>
        </ol>

        <BatchSummary
          v-model:label="label" class="side" :program="program?.name ?? 'None chosen'" :role="ROLES.find((r) => r.id === role)?.label ?? role" :papers="papersLine"
          :count="plan.length" :concurrency="concurrency" :casting="casting" :open="open" :blocker="blocker" :error="error" :sending="sending"
        />
      </div>
    </form>
  </PPage>
</template>

<style scoped>
/* The same guided path as adding papers: three steps of yours under strong
   rules, your choices and the start bar beside them. */
.frame {
  container: batch / inline-size;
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
  align-items: flex-start;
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

.part > :deep(.program),
.roles {
  align-self: stretch;
}

.roles {
  display: grid;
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

.pace label {
  min-width: 44px;
}

.note {
  margin: 0;
  font-size: var(--pn-text-sm);
}

.side {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-5));
}

@container batch (max-width: 900px) {
  .launch {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-6);
  }

  .side {
    position: static;
  }
}

@container batch (max-width: 520px) {
  .roles {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
