<script setup lang="ts">
// Launch a batch: one program and role over every submission in a folder.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PField from '../../../kernel/ui/PField.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import { ROLES, type Casting, type JobRole } from '../api'
import { kindLabel } from '../format'
import { useReviewStore } from '../store'
import CastingPreview from '../launch/CastingPreview.vue'
import FolderPicker from './FolderPicker.vue'
import { planItems } from './model'
import { useBatchStore } from './store'

const review = useReviewStore()
const batches = useBatchStore()
const router = useRouter()
const programId = ref('')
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

onMounted(() => {
  if (!review.programs.length) void review.loadPrograms()
})
</script>

<template>
  <PPage title="Start a batch" :crumbs="[{ label: 'Papers', to: '/review' }, { label: 'Batches', to: '/review/batches' }]">
    <template #meta>One program and one role over every paper in a folder.</template>
    <PEmpty v-if="review.error" title="Could not load programs" tone="bad">{{ review.error.message }}<template #actions><PButton @click="review.loadPrograms()">Reload programs</PButton></template></PEmpty>
    <form class="pn-flow" @submit.prevent="start">
      <div class="pn-steps">
        <section class="pn-step">
          <h2><span class="pn-step-n">1</span>Program and role</h2>
          <PField label="Program">
            <template #default="{ id }">
              <select :id="id" v-model="programId" class="pn-input" required>
                <option value="" disabled>Choose a program</option>
                <option v-for="p in review.programs" :key="p.programId" :value="p.programId">{{ p.name }} ({{ kindLabel(p.kind) }})</option>
              </select>
            </template>
          </PField>
          <CastingPreview v-if="programId" :casting="casting" :loading="castingLoading" :error="castingError" />
          <div class="f">
            <span class="pn-label">Your role</span>
            <div class="pn-seg roles" role="radiogroup" aria-label="Your role">
              <label v-for="r in ROLES" :key="r.id" :class="{ on: role === r.id }">
                <input v-model="role" type="radio" name="batch-role" :value="r.id" />
                {{ r.label }}
              </label>
            </div>
            <p class="pn-faint note">{{ ROLES.find((r) => r.id === role)?.hint }}</p>
          </div>
        </section>
        <section class="pn-step">
          <h2><span class="pn-step-n">2</span>Papers</h2>
          <FolderPicker v-model="files" v-model:skipped="skipped" />
        </section>
        <section class="pn-step">
          <h2><span class="pn-step-n">3</span>Pace</h2>
          <div class="f">
            <span class="pn-label">Reviews at a time</span>
            <div class="pn-seg pace" role="radiogroup" aria-label="Reviews at a time">
              <label v-for="n in 4" :key="n" :class="{ on: concurrency === n }">
                <input v-model.number="concurrency" type="radio" name="batch-pace" :value="n" />
                {{ n }}
              </label>
            </div>
            <p class="pn-faint note">More at once finishes sooner but loads the model servers harder. Local fleets do best with 1 or 2.</p>
          </div>
        </section>
      </div>
      <POwn by="you" label="Your choices" class="pn-slip">
        <label class="f">
          <span>Label</span>
          <input v-model="label" class="pn-input" type="text" maxlength="120" :placeholder="program?.name ?? 'The program name'" />
        </label>
        <dl>
          <dt>Program</dt>
          <dd :class="{ 'pn-faint': !program }">{{ program?.name ?? 'None chosen' }}</dd>
          <dt>Role</dt>
          <dd>{{ ROLES.find((r) => r.id === role)?.label }}</dd>
          <dt>Papers</dt>
          <dd :class="['pn-num', { 'pn-faint': !plan.length }]">{{ plan.length ? `${plan.length} from ${files.length} ${files.length === 1 ? 'file' : 'files'}` : 'No folder chosen' }}</dd>
          <dt>At a time</dt>
          <dd class="pn-num">{{ concurrency }}</dd>
        </dl>
        <p v-if="error" class="err" role="alert">{{ error }}</p>
        <p v-if="blocker" class="pn-muted note">{{ blocker }}</p>
        <PButton type="submit" variant="primary" size="lg" icon="play" :disabled="!ready" :loading="sending">
          Start {{ plan.length ? `${plan.length} ${plan.length === 1 ? 'panel' : 'panels'}` : 'the batch' }}
        </PButton>
        <p class="pn-faint note">Every paper runs a full panel. On local models a batch takes many minutes per paper.</p>
      </POwn>
    </form>
  </PPage>
</template>

<style scoped>
.f {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  font-size: var(--pn-text-sm);
}

label.f {
  align-items: stretch;
}

/* Five roles do not fit a phone on one line; there they sit three over two, each row filled. */
@media (max-width: 600px) {
  .roles {
    align-self: stretch;
    display: grid;
    grid-template-columns: repeat(6, 1fr);
  }
  .roles > * {
    grid-column: span 2;
  }
  .roles > :nth-child(n + 4) {
    grid-column: span 3;
  }
}

.pace label {
  min-width: 44px;
}

.note {
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
