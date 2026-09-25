<script setup lang="ts">
// Reviews under one program side by side: each submission's decisions as
// score cells, sortable by any criterion, exportable as CSV for a gradebook
// or a lab sheet. Ranking with uncertainty and calibration need ensembles
// (S3.10); this view states that rather than inventing a spread.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { jobStatus, roleLabel } from './format'
import { useReviewStore } from './store'

const review = useReviewStore()
const route = useRoute()
const router = useRouter()
const programId = ref(typeof route.query.program === 'string' ? route.query.program : '')
const sortBy = ref<string | null>(null)
const csvUrl = ref<string | null>(null)

const jobs = computed(() => review.jobs.filter((j) => j.programId === programId.value && j.decisions.length))
const criteria = computed(() => {
  const seen = new Map<string, string>()
  for (const j of jobs.value) for (const d of j.decisions) if (!seen.has(d.criterionId)) seen.set(d.criterionId, d.title)
  return [...seen].map(([id, title]) => ({ id, title }))
})
const valueOf = (jobId: string, cid: string) => jobs.value.find((j) => j.jobId === jobId)?.decisions.find((d) => d.criterionId === cid)?.value ?? null
const rows = computed(() => {
  const list = [...jobs.value]
  const key = sortBy.value
  if (key) list.sort((a, b) => Number(valueOf(b.jobId, key) ?? -Infinity) - Number(valueOf(a.jobId, key) ?? -Infinity))
  return list
})
const pending = computed(() => review.jobs.filter((j) => j.programId === programId.value && !j.decisions.length).length)

function csv(): void {
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const head = ['title', 'role', ...criteria.value.map((c) => c.title), 'label', 'job_id']
  const lines = rows.value.map((j) => [j.title, j.role, ...criteria.value.map((c) => valueOf(j.jobId, c.id)), j.decisions[0]?.label ?? '', j.jobId].map(esc).join(','))
  if (csvUrl.value) URL.revokeObjectURL(csvUrl.value)
  csvUrl.value = URL.createObjectURL(new Blob([[head.map(esc).join(','), ...lines].join('\n')], { type: 'text/csv' }))
}

watch(programId, (p) => void router.replace({ query: p ? { program: p } : {} }))
watch(rows, () => (csvUrl.value = null))
onMounted(() => {
  void review.loadJobs()
  void review.loadPrograms()
})
</script>

<template>
  <PPage title="Compare reviews" :crumbs="[{ label: 'Reviews', to: '/review' }]">
    <template #meta>Decisions of every review under one program, side by side.</template>
    <template #actions>
      <PButton v-if="!csvUrl" icon="export" :disabled="!rows.length" @click="csv">Prepare CSV</PButton>
      <PButton v-else variant="primary" icon="export" :href="csvUrl" :download="`${programId}-decisions.csv`">Download CSV</PButton>
    </template>
    <div class="bar">
      <select v-model="programId" class="pn-input" aria-label="Program">
        <option value="" disabled>Choose a program</option>
        <option v-for="p in review.programs" :key="p.programId" :value="p.programId">{{ p.name }}</option>
      </select>
      <span v-if="pending" class="pn-faint">{{ pending }} {{ pending === 1 ? 'review has' : 'reviews have' }} no decisions yet.</span>
    </div>
    <PEmpty v-if="!programId" title="Choose a program" icon="program">Compare works within one program, where criteria and scales match.</PEmpty>
    <PEmpty v-else-if="!rows.length" title="No decided reviews under this program" icon="document" />
    <div v-else class="pn-scroll-x">
      <table class="pn-table">
        <thead>
          <tr>
            <th>Submission</th>
            <th v-for="c in criteria" :key="c.id" class="c">
              <button type="button" :class="['sort', { on: sortBy === c.id }]" @click="sortBy = sortBy === c.id ? null : c.id">{{ c.title }}</button>
            </th>
            <th>Role</th>
            <th>State</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="j in rows" :key="j.jobId" class="is-link" @click="router.push({ name: 'review-job', params: { jobId: j.jobId } })">
            <td class="t"><RouterLink :to="{ name: 'review-job', params: { jobId: j.jobId } }" @click.stop>{{ j.title }}</RouterLink></td>
            <td v-for="c in criteria" :key="c.id" class="c"><PScoreCell :value="valueOf(j.jobId, c.id)" /></td>
            <td>{{ roleLabel(j.role) }}</td>
            <td><PStatus :status="jobStatus(j).status" :label="jobStatus(j).label" /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="pn-faint note">
      Ranking with uncertainty, calibration by criterion and disagreement flags across a cohort need ensemble runs (slice S3.10). Comparing versions of one submission needs submission versions (S3.12).
    </p>
  </PPage>
</template>

<style scoped>
.bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.bar .pn-input {
  width: auto;
  min-width: 260px;
}

.c {
  text-align: center;
}

.sort {
  border: 0;
  background: none;
  font: inherit;
  color: inherit;
  text-transform: inherit;
  letter-spacing: inherit;
  cursor: pointer;
}

.sort.on {
  color: var(--pn-text);
  text-decoration: underline;
}

.t a {
  color: var(--pn-text);
  font-weight: 500;
}

.note {
  margin-top: 20px;
  font-size: var(--pn-text-sm);
  max-width: 80ch;
}
</style>
