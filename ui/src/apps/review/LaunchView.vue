<script setup lang="ts">
// Launch a review: choose sources, a program, check the panel it will run
// on, pick your role, and start the job.
import '../../kernel/run/run.css'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import type { SourceInfo } from '../../kernel/source/adapters'
import SourceUpload from '../../kernel/source/SourceUpload.vue'
import { useSourcesStore } from '../../kernel/stores/sources'
import { needsPolicyAck, ROLES, type Casting, type JobRole, type PolicyAck, type PolicyWarning } from './api'
import PolicyAckDialog from './PolicyAckDialog.vue'
import { useReviewStore } from './store'

const review = useReviewStore()
const sources = useSourcesStore()
const router = useRouter()

const sourceIds = ref<string[]>([])
const programId = ref('')
const role = ref<JobRole>('author')
const title = ref('')
const casting = shallowRef<Casting | null>(null)
const castingError = ref<string | null>(null)
const warning = shallowRef<PolicyWarning | null>(null)
const launching = ref(false)
const failure = ref<string | null>(null)

const ready = computed(() => sources.items.filter((s) => s.status === 'ready'))
const program = computed(() => review.programs.find((p) => p.programId === programId.value) ?? null)
const ack = computed(() => needsPolicyAck(program.value, role.value, casting.value))
const canLaunch = computed(() => sourceIds.value.length > 0 && !!programId.value && !!casting.value && !launching.value)

onMounted(() => {
  void sources.load()
  void review.loadPrograms()
})

watch(programId, async (id) => {
  casting.value = null
  castingError.value = null
  if (!id) return
  try {
    casting.value = await review.casting(id)
  } catch (cause) {
    castingError.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
})

function uploaded(source: SourceInfo): void {
  sourceIds.value = [...sourceIds.value, source.sourceId]
  if (!title.value) title.value = source.title
}

async function start(): Promise<void> {
  if (!canLaunch.value) return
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
  try {
    const job = await review.launch({ sourceIds: sourceIds.value, programId: programId.value, role: role.value, title: title.value.trim() || undefined, policyAck })
    await router.push({ name: 'review-job', params: { jobId: job.jobId } })
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    launching.value = false
  }
}
</script>

<template>
  <div class="launch">
    <h1>New review</h1>

    <section class="pn-panel">
      <h2>1. What to review</h2>
      <SourceUpload @ready="uploaded" />
      <p v-if="ready.length === 0" class="pn-muted">No parsed sources yet. Upload one above.</p>
      <ul class="choices">
        <li v-for="s in ready" :key="s.sourceId">
          <label><input v-model="sourceIds" type="checkbox" :value="s.sourceId" /> {{ s.title }} <span class="pn-muted">{{ s.mime }}</span></label>
        </li>
      </ul>
    </section>

    <section class="pn-panel">
      <h2>2. Program</h2>
      <p v-if="review.error" class="pn-error">{{ review.error.message }}</p>
      <ul class="choices">
        <li v-for="p in review.programs" :key="p.programId">
          <label>
            <input v-model="programId" type="radio" name="program" :value="p.programId" />
            <strong>{{ p.name }}</strong>
            <span class="pn-muted">{{ p.kind }}, {{ p.criteria }} criteria, {{ p.panel }} seats, {{ p.confidentiality }}</span>
          </label>
        </li>
      </ul>
    </section>

    <section v-if="programId" class="pn-panel">
      <h2>3. Panel</h2>
      <p v-if="castingError" class="pn-error">{{ castingError }}</p>
      <p v-else-if="!casting" class="pn-muted">Loading the panel.</p>
      <template v-else>
        <p class="pn-muted">Lineup {{ casting.lineup }}. Model families: {{ casting.panelFamilies.join(', ') || 'none' }}.</p>
        <table class="seats">
          <thead><tr><th>Seat</th><th>Model</th><th>Family</th><th>Node</th><th>Where</th></tr></thead>
          <tbody>
            <tr v-for="s in casting.seats" :key="s.roleId">
              <td>{{ s.displayRole }}</td>
              <td>{{ s.modelKey }}<span v-if="s.thinking" class="pn-muted"> (thinking)</span></td>
              <td>{{ s.family }}</td>
              <td>{{ s.node }}</td>
              <td><span class="pn-badge" :data-tone="s.locality === 'cloud' ? 'warn' : 'ok'">{{ s.locality }}</span></td>
            </tr>
          </tbody>
        </table>
        <p v-for="w in casting.warnings" :key="w" class="warn">{{ w }}</p>
      </template>
    </section>

    <section class="pn-panel">
      <h2>4. Your role</h2>
      <ul class="choices">
        <li v-for="r in ROLES" :key="r.id">
          <label><input v-model="role" type="radio" name="role" :value="r.id" /> <strong>{{ r.label }}</strong> <span class="pn-muted">{{ r.hint }}</span></label>
        </li>
      </ul>
      <label class="title">Title <input v-model="title" class="pn-input" type="text" placeholder="Optional" /></label>
      <p v-if="ack.needed" class="warn">This program asks you to acknowledge your venue's policy before launch.</p>
    </section>

    <div class="actions">
      <button type="button" class="pn-btn" data-variant="primary" :disabled="!canLaunch" @click="start">
        {{ launching ? 'Launching' : 'Launch' }}
      </button>
      <p v-if="failure" class="pn-error" role="alert">{{ failure }}</p>
    </div>

    <PolicyAckDialog v-if="warning" :warning="warning" :cloud="ack.cloud" @confirm="launch" @cancel="warning = null" />
  </div>
</template>

<style scoped>
.launch {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  max-width: 900px;
}

h1 {
  font-size: 20px;
}

.choices {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.choices label {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
  align-items: baseline;
  cursor: pointer;
}

.seats {
  border-collapse: collapse;
  font-size: 13px;
}

.seats th,
.seats td {
  text-align: left;
  padding: var(--pn-space-1) var(--pn-space-3) var(--pn-space-1) 0;
  border-bottom: 1px solid var(--pn-border);
}

.seats th {
  color: var(--pn-text-muted);
  font-weight: 600;
}

.warn {
  margin: 0;
  color: var(--pn-warn);
  font-size: 13px;
}

.title {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.title input {
  flex: 1;
}

.actions {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
}
</style>
