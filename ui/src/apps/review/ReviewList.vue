<script setup lang="ts">
// All review jobs, filterable by text, program, role and state.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import { fullLabel, shortLabel } from '../../kernel/record/label'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import { ROLES } from './api'
import { JOB_STATE_LABELS, jobStatus, roleLabel } from './format'
import { useReviewStore } from './store'
import { useProgramsStore } from './programs/store'

const review = useReviewStore()
const router = useRouter()
const programs = useProgramsStore()
const error = ref<string | null>(null)
const loading = ref(true)
const q = ref('')
const program = ref('')
const role = ref('')
const state = ref('')

const STATES = JOB_STATE_LABELS
const programName = (id: string) => programs.all.find((p) => p.program_id === id)?.name ?? id
const scale = (pid: string, cid: string) => programs.all.find((p) => p.program_id === pid)?.criteria.find((c) => c.criterion_id === cid)?.scale

const rows = computed(() =>
  review.jobs.filter((j) => {
    if (q.value && !j.title.toLowerCase().includes(q.value.toLowerCase())) return false
    if (program.value && j.programId !== program.value) return false
    if (role.value && j.role !== role.value) return false
    if (state.value && jobStatus(j).label !== state.value) return false
    return true
  }),
)
const filtered = computed(() => !!(q.value || program.value || role.value || state.value))

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    await Promise.all([review.loadJobs(), programs.list()])
    if (review.error) error.value = review.error.detail ?? review.error.message
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.detail ?? cause.message : String(cause)
  } finally {
    loading.value = false
  }
}
function clearFilters(): void { q.value = ''; program.value = ''; role.value = ''; state.value = '' }
onMounted(load)
</script>

<template>
  <PPage title="All reviews" :crumbs="[{ label: 'Papers', to: '/review' }]">
    <template #meta>
      <span v-if="review.jobs.length">{{ review.jobs.length }} reviews</span>
    </template>
    <template #actions>
      <PButton icon="runs" :to="{ name: 'review-batches' }">Batches</PButton>
    </template>
    <template v-if="review.jobs.length" #primary><PButton variant="primary" icon="plus" :to="{ name: 'review-new' }">Add papers</PButton></template>

    <div class="filters">
      <input v-model="q" class="pn-input search" type="search" placeholder="Filter by title" aria-label="Filter by title" />
      <select v-model="program" class="pn-input" aria-label="Program">
        <option value="">All programs</option>
        <option v-for="p in programs.all" :key="p.program_id" :value="p.program_id">{{ p.name }}</option>
      </select>
      <select v-model="role" class="pn-input" aria-label="Role">
        <option value="">Any role</option>
        <option v-for="r in ROLES" :key="r.id" :value="r.id">{{ r.label }}</option>
      </select>
      <select v-model="state" class="pn-input" aria-label="State">
        <option value="">Any state</option>
        <option v-for="s in STATES" :key="s" :value="s">{{ s }}</option>
      </select>
    </div>

    <PEmpty v-if="error" title="Could not load reviews" tone="bad" icon="alert">
      {{ error }}
      <template #actions><PButton size="sm" @click="load">Reload reviews</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="loading && !review.jobs.length" :lines="6" />
    <PEmpty v-else-if="!review.jobs.length" title="No reviews yet" icon="document">
      Add a paper to start a panel under one program.
      <template #actions><PButton variant="primary" :to="{ name: 'review-new' }">Add papers</PButton></template>
    </PEmpty>
    <PEmpty v-else-if="!rows.length && filtered" title="No reviews match these filters" icon="search">Try a different title, program, role, or state.<template #actions><PButton @click="clearFilters">Clear filters</PButton></template></PEmpty>
    <div v-else class="pn-scroll-x">
      <table class="pn-table pn-table--stack">
        <thead>
          <tr>
            <th>Paper</th>
            <th>Decisions</th>
            <th>Program</th>
            <th>Role</th>
            <th>State</th>
            <th class="r">Started</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="j in rows" :key="j.jobId" class="is-link" @click="router.push({ name: 'review-job', params: { jobId: j.jobId } })">
            <td data-label="Paper" class="title">
              <RouterLink class="pn-source-title" :to="{ name: 'review-job', params: { jobId: j.jobId } }" @click.stop>{{ j.title }}</RouterLink>
            </td>
            <td data-label="Panel decisions">
              <POwn v-if="j.decisions.length" by="panel" label="Panel decisions" inline><span class="cells">
                <PScoreCell v-for="d in j.decisions" :key="d.criterionId" :value="d.value" :min="scale(j.programId, d.criterionId)?.min ?? undefined" :max="scale(j.programId, d.criterionId)?.max ?? undefined" size="sm" :title="d.title" />
                <span v-if="j.decisions[0]?.label" class="lbl" :title="fullLabel(j.decisions[0].label)">{{ shortLabel(j.decisions[0].label) }}</span>
              </span></POwn>
              <span v-else class="pn-faint">No decisions yet</span>
            </td>
            <td data-label="Program">{{ programName(j.programId) }}</td>
            <td data-label="Role">{{ roleLabel(j.role) }}</td>
            <td data-label="State"><PStatus :status="jobStatus(j).status" :label="jobStatus(j).label" /></td>
            <td data-label="Started" class="r pn-faint">{{ formatWhen(j.createdAt) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </PPage>
</template>

<style scoped>
.filters {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.filters .pn-input {
  width: auto;
  min-width: 150px;
}

.filters .search {
  flex: 1;
  min-width: 220px;
}

.title a {
  color: var(--pn-text);
  font-weight: 500;
}

.cells {
  display: inline-flex;
  gap: 2px;
  align-items: center;
  flex-wrap: wrap;
}

.lbl {
  display: inline-block;
  max-width: 22ch;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: middle;
  margin-left: 8px;
  font-weight: 500;
  white-space: nowrap;
}

.r {
  text-align: right;
  white-space: nowrap;
}
@media (max-width: 600px) {
  .filters .pn-input { width: 100%; min-width: 0; }
  .r { text-align: left; }
  .lbl { white-space: normal; }
}
</style>
