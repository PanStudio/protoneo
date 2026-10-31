<script setup lang="ts">
// All review jobs, filterable by text, program, role and state.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fullLabel, shortLabel } from '../../kernel/record/label'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import { ROLES } from './api'
import { JOB_STATE_LABELS, jobStatus, roleLabel } from './format'
import { useReviewStore } from './store'

const review = useReviewStore()
const router = useRouter()
const q = ref('')
const program = ref('')
const role = ref('')
const state = ref('')

const STATES = JOB_STATE_LABELS
const programName = (id: string) => review.programs.find((p) => p.programId === id)?.name ?? id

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

onMounted(() => {
  void review.loadJobs()
  if (!review.programs.length) void review.loadPrograms()
})
</script>

<template>
  <PPage title="Reviews">
    <template #meta>
      <span v-if="review.jobs.length">{{ review.jobs.length }} reviews</span>
    </template>
    <template #actions>
      <PButton icon="runs" :to="{ name: 'review-batches' }">Batches</PButton>
      <PButton variant="primary" icon="plus" :to="{ name: 'review-new' }">New review</PButton>
    </template>

    <div class="filters">
      <input v-model="q" class="pn-input search" type="search" placeholder="Filter by title" aria-label="Filter by title" />
      <select v-model="program" class="pn-input" aria-label="Program">
        <option value="">All programs</option>
        <option v-for="p in review.programs" :key="p.programId" :value="p.programId">{{ p.name }}</option>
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

    <PEmpty v-if="review.error" title="Could not load reviews" tone="bad" icon="alert">
      {{ review.error.message }}
      <template #actions><PButton size="sm" @click="review.loadJobs()">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="review.loading && !review.jobs.length" :lines="6" />
    <PEmpty v-else-if="!review.jobs.length" title="No reviews yet" icon="document">
      Start one with New review. Each review runs a panel over one submission under one program.
    </PEmpty>
    <PEmpty v-else-if="!rows.length && filtered" title="No reviews match these filters" icon="search" />
    <div v-else class="pn-scroll-x">
      <table class="pn-table">
        <thead>
          <tr>
            <th>Submission</th>
            <th>Decisions</th>
            <th>Program</th>
            <th>Role</th>
            <th>State</th>
            <th class="r">Started</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="j in rows" :key="j.jobId" class="is-link" @click="router.push({ name: 'review-job', params: { jobId: j.jobId } })">
            <td class="title">
              <RouterLink :to="{ name: 'review-job', params: { jobId: j.jobId } }" @click.stop>{{ j.title }}</RouterLink>
            </td>
            <td>
              <span class="cells">
                <PScoreCell v-for="d in j.decisions" :key="d.criterionId" :value="d.value" size="sm" :title="d.title" />
                <span v-if="j.decisions[0]?.label" class="lbl" :title="fullLabel(j.decisions[0].label)">{{ shortLabel(j.decisions[0].label) }}</span>
              </span>
            </td>
            <td>{{ programName(j.programId) }}</td>
            <td>{{ roleLabel(j.role) }}</td>
            <td><PStatus :status="jobStatus(j).status" :label="jobStatus(j).label" /></td>
            <td class="r pn-faint">{{ formatWhen(j.createdAt) }}</td>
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
</style>
