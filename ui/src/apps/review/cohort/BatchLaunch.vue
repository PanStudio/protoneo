<script setup lang="ts">
// Launch a batch: one program and role over every submission in a folder.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PField from '../../../kernel/ui/PField.vue'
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
    <PEmpty v-if="review.error" title="Could not load programs" tone="bad">{{ review.error.message }}<template #actions><PButton @click="review.loadPrograms()">Reload programs</PButton></template></PEmpty>
    <form class="form pn-own--you" @submit.prevent="start">
      <PField label="Program">
        <template #default="{ id }">
          <select :id="id" v-model="programId" class="pn-input" required>
            <option value="" disabled>Choose a program</option>
            <option v-for="p in review.programs" :key="p.programId" :value="p.programId">{{ p.name }} ({{ kindLabel(p.kind) }})</option>
          </select>
        </template>
      </PField>
      <CastingPreview v-if="programId" :casting="casting" :loading="castingLoading" :error="castingError" />
      <PField label="Your role" :hint="ROLES.find((r) => r.id === role)?.hint">
        <template #default="{ id }">
          <select :id="id" v-model="role" class="pn-input">
            <option v-for="r in ROLES" :key="r.id" :value="r.id">{{ r.label }}</option>
          </select>
        </template>
      </PField>
      <PField label="Label" optional hint="Shown in the batch list. The program name is used when empty.">
        <template #default="{ id }"><input :id="id" v-model="label" class="pn-input" type="text" maxlength="120" /></template>
      </PField>
      <PField label="Reviews at a time" hint="More at once finishes sooner but loads the model servers harder. Local fleets do best with 1 or 2.">
        <template #default="{ id }">
          <select :id="id" v-model.number="concurrency" class="pn-input narrow"><option v-for="n in 4" :key="n" :value="n">{{ n }}</option></select>
        </template>
      </PField>
      <div class="folder">
        <span class="pn-label">Submissions</span>
        <FolderPicker v-model="files" v-model:skipped="skipped" />
      </div>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
      <p v-if="blocker" class="pn-faint note">{{ blocker }}</p>
      <div class="actions">
        <PButton type="submit" variant="primary" icon="play" :disabled="!ready" :loading="sending">
          Start {{ plan.length ? `${plan.length} panel${plan.length === 1 ? '' : 's'}` : 'the batch' }}
        </PButton>
        <span class="pn-faint note">Every submission runs a full panel. On local models a batch takes many minutes per submission.</span>
      </div>
    </form>
  </PPage>
</template>

<style scoped>
.form {
  display: flex;
  flex-direction: column;
  gap: 22px;
  max-width: 720px;
}

.narrow {
  width: auto;
  min-width: 100px;
}

.folder {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.note {
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.actions {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
</style>
