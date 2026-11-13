<script setup lang="ts">
// Reviews under one program side by side: each submission's decisions as
// score cells, sortable by any criterion, exportable as CSV for a gradebook
// or a lab sheet. Ranking with uncertainty and calibration need ensembles
// (S3.10); this view states that rather than inventing a spread.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PField from '../../kernel/ui/PField.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { compareDecisions, decisionsCsv } from './cohort/comparison'
import { jobStatus, roleLabel } from './format'
import { useReviewStore } from './store'
import { useProgramsStore } from './programs/store'

const review = useReviewStore()
const route = useRoute()
const router = useRouter()
const programId = ref(typeof route.query.program === 'string' ? route.query.program : '')
const sortBy = ref<string | null>(null)
const csvUrl = ref<string | null>(null)
const programs = useProgramsStore()
const loading = ref(true)
const error = ref<string | null>(null)
const scale = (id: string) => programs.all.find((p) => p.program_id === programId.value)?.criteria.find((c) => c.criterion_id === id)?.scale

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
  if (key) list.sort((a, b) => compareDecisions(valueOf(a.jobId, key), valueOf(b.jobId, key)))
  return list
})
const pending = computed(() => review.jobs.filter((j) => j.programId === programId.value && !j.decisions.length).length)

function csv(): void {
  clearCsv()
  csvUrl.value = URL.createObjectURL(new Blob([decisionsCsv(rows.value, criteria.value)], { type: 'text/csv;charset=utf-8' }))
}
function clearCsv(): void {
  if (csvUrl.value) URL.revokeObjectURL(csvUrl.value)
  csvUrl.value = null
}
async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    await Promise.all([review.loadJobs(), programs.list()])
    if (review.error) error.value = review.error.detail ?? review.error.message
    if (!programId.value) programId.value = review.jobs.find((j) => j.decisions.length)?.programId ?? programs.all[0]?.program_id ?? ''
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.detail ?? cause.message : String(cause)
  } finally {
    loading.value = false
  }
}

watch(programId, (p) => void router.replace({ query: p ? { program: p } : {} }))
watch(rows, clearCsv)
onBeforeUnmount(clearCsv)
onMounted(load)
</script>

<template>
  <PPage title="Compare papers" :crumbs="[{ label: 'Papers', to: '/review' }]">
    <template #meta>Decisions of every review under one program, side by side.</template>
    <template #primary>
      <PButton v-if="!csvUrl" variant="primary" icon="export" :disabled="!rows.length || loading || !!error" @click="csv">Prepare CSV</PButton>
      <PButton v-else variant="primary" icon="export" :href="csvUrl" :download="`${programId}-decisions.csv`">Download CSV</PButton>
    </template>
    <div class="bar">
      <PField v-slot="{ id }" label="Program">
        <select :id="id" v-model="programId" class="pn-input">
          <option value="" disabled>Choose a program</option>
          <option v-for="p in programs.all" :key="p.program_id" :value="p.program_id">{{ p.name }}</option>
        </select>
      </PField>
      <PField v-if="criteria.length" v-slot="{ id }" label="Sort decisions">
        <select :id="id" v-model="sortBy" class="pn-input">
          <option :value="null">Original order</option>
          <option v-for="c in criteria" :key="c.id" :value="c.id">{{ c.title }} (descending)</option>
        </select>
      </PField>
      <span v-if="pending" class="pn-faint pending">{{ pending }} {{ pending === 1 ? 'review has' : 'reviews have' }} no decisions yet.</span>
    </div>
    <PEmpty v-if="error" title="Could not load decisions" tone="bad">{{ error }}<template #actions><PButton @click="load">Reload decisions</PButton></template></PEmpty>
    <PSkeleton v-else-if="loading" :lines="6" />
    <PEmpty v-else-if="!programId" title="No program selected" icon="program">Compare papers within one program, where criteria and scales match.</PEmpty>
    <PEmpty v-else-if="!rows.length" title="No decisions under this program yet" icon="document">The panels have not recorded decisions for these papers.<template #actions><PButton :to="{ name: 'review-queue', query: { program: programId } }">Open papers</PButton></template></PEmpty>
    <div v-else class="pn-scroll-x">
      <table class="pn-table pn-table--stack">
        <thead>
          <tr>
            <th class="p">Paper</th>
            <th v-for="c in criteria" :key="c.id" class="c" :aria-sort="sortBy === c.id ? 'descending' : 'none'">{{ c.title }}</th>
            <th>Role</th>
            <th>State</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="j in rows" :key="j.jobId" class="is-link" @click="router.push({ name: 'review-job', params: { jobId: j.jobId } })">
            <td data-label="Paper" class="t pn-source-title pn-cell-bare"><RouterLink :to="{ name: 'review-job', params: { jobId: j.jobId } }" @click.stop>{{ j.title }}</RouterLink></td>
            <td v-for="c in criteria" :key="c.id" :data-label="c.title" class="c"><PScoreCell :value="valueOf(j.jobId, c.id)" :min="scale(c.id)?.min ?? undefined" :max="scale(c.id)?.max ?? undefined" /></td>
            <td data-label="Role" class="pn-cell-meta">{{ roleLabel(j.role) }}</td>
            <td data-label="State" class="pn-cell-meta"><PStatus :status="jobStatus(j).status" :label="jobStatus(j).label" /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="pn-faint note">
      These are recorded panel decisions, not confidence intervals. Open a paper for its cruxes and evidence, or a batch for cohort spread and calibration.
    </p>
  </PPage>
</template>

<style scoped>
/* Sits on the controls' centre line: the fields above it carry a label row. */
.pending {
  align-self: flex-end;
  min-height: var(--pn-control-height);
  display: inline-flex;
  align-items: center;
  font-size: var(--pn-text-sm);
}

.bar {
  display: flex;
  align-items: end;
  gap: 12px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.bar .pn-input {
  width: 100%;
}

.bar .pn-field {
  flex: 0 1 340px;
}

.c {
  text-align: center;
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
@media (max-width: 600px) {
  .bar .pn-field { flex-basis: 100%; }
  /* A stacked score is one line: the criterion, then its chip at the right edge. */
  td.c {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  td.c::before {
    margin: 0;
  }
}

/* The paper's own title keeps a readable measure beside the score columns. */
.p {
  min-width: 260px;
}

th.c {
  min-width: 96px;
  white-space: normal;
  vertical-align: bottom;
}

.t {
  font-size: var(--pn-text-md);
}

.t a {
  color: var(--pn-text);
}
</style>
