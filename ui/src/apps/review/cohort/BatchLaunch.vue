<script setup lang="ts">
// Launch a batch: one program and role over every submission in a folder.
// A venue program asks for the same policy acknowledgment as a single review.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PField from '../../../kernel/ui/PField.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import { needsPolicyAck, ROLES, type Casting, type JobRole, type PolicyAck, type PolicyWarning } from '../api'
import { kindLabel } from '../format'
import PolicyAckDialog from '../launch/PolicyAckDialog.vue'
import { useReviewStore } from '../store'
import FolderPicker from './FolderPicker.vue'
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
const warning = shallowRef<PolicyWarning | null>(null)
const sending = ref(false)
const error = ref<string | null>(null)

const program = computed(() => review.programs.find((p) => p.programId === programId.value) ?? null)
const ack = computed(() => needsPolicyAck(program.value, role.value, casting.value))
const ready = computed(() => !!program.value && files.value.length > 0 && !sending.value)

watch(programId, async (id) => {
  casting.value = null
  if (id) casting.value = await review.casting(id).catch(() => null)
})

async function start(): Promise<void> {
  if (!ready.value) return
  if (ack.value.needed) {
    warning.value = await review.policyWarning()
    return
  }
  await send(null)
}

async function send(policyAck: PolicyAck | null): Promise<void> {
  warning.value = null
  sending.value = true
  error.value = null
  try {
    const batch = await batches.launch({ programId: programId.value, role: role.value, label: label.value.trim(), concurrency: concurrency.value, policyAck, files: files.value })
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
  <PPage title="New batch" :crumbs="[{ label: 'Reviews', to: '/review' }, { label: 'Batches', to: '/review/batches' }]">
    <form class="form" @submit.prevent="start">
      <PField label="Program">
        <template #default="{ id }">
          <select :id="id" v-model="programId" class="pn-input" required>
            <option value="" disabled>Choose a program</option>
            <option v-for="p in review.programs" :key="p.programId" :value="p.programId">{{ p.name }} ({{ kindLabel(p.kind) }})</option>
          </select>
        </template>
      </PField>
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
      <p v-if="ack.needed" class="pn-muted note">You will confirm the venue-policy notice before the batch starts.</p>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
      <div class="actions">
        <PButton type="submit" variant="primary" icon="play" :disabled="!ready" :loading="sending">
          Start {{ files.length ? `reviewing ${files.length} document${files.length === 1 ? '' : 's'}` : 'batch' }}
        </PButton>
        <span class="pn-faint note">Every submission runs a full panel. On local models a batch takes many minutes per submission.</span>
      </div>
    </form>
    <PolicyAckDialog v-if="warning" :warning="warning" :cloud="ack.cloud" @confirm="send" @cancel="warning = null" />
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
