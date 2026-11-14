<script setup lang="ts">
// One batch: its progress while it runs, then the ranked cohort table, the
// calibration of each criterion, and the table as CSV.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PGone from '../../../kernel/ui/PGone.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../../kernel/ui/status'
import { roleLabel } from '../format'
import { useReviewStore } from '../store'
import BatchProgress from './BatchProgress.vue'
import CalibrationChart from './CalibrationChart.vue'
import CohortTable from './CohortTable.vue'
import type { Batch, Cohort, CriterionInfo } from './model'
import { useBatchStore } from './store'

const props = defineProps<{ batchId: string }>()
const store = useBatchStore()
const review = useReviewStore()
const route = useRoute()
const router = useRouter()
const batch = shallowRef<Batch | null>(null)
const cohort = shallowRef<Cohort | null>(null)
const criteria = shallowRef<CriterionInfo[]>([])
const error = ref<string | null>(null)
/** The server has no batch at this address: nothing to reload. */
const missing = ref(false)
const cohortError = ref<string | null>(null)
const resuming = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null
let generation = 0
let cohortVersion = 0

const rankBy = computed(() => (typeof route.query.rank_by === 'string' ? route.query.rank_by : null))
const shown = computed(() => criteria.value.filter((c) => !cohort.value || cohort.value.criteria.includes(c.criterionId)))
const programName = computed(() => review.programs.find((p) => p.programId === batch.value?.programId)?.name ?? batch.value?.programId ?? '')
const jobs = computed(() => new Map((batch.value?.items ?? []).map((i) => [i.itemKey, i.jobId])))
const doneCount = computed(() => batch.value?.counts.completed ?? 0)
const resumable = computed(() => !!batch.value && !batch.value.running && batch.value.items.some((i) => i.status !== 'completed'))
// Until a paper finishes there is nothing to rank; the progress above already names each paper's state.
const ranked = computed(() => cohort.value?.rows.some((r) => r.status === 'completed') ?? false)

function message(cause: unknown): string {
  if (!(cause instanceof ApiError)) throw cause
  return cause.detail ?? cause.message
}

async function poll(mine = generation): Promise<void> {
  if (timer) clearTimeout(timer)
  try {
    const next = await store.get(props.batchId)
    if (mine !== generation) return
    if (!criteria.value.length) {
      const found = await store.criteria(next.programId)
      if (mine !== generation) return
      criteria.value = found
    }
    batch.value = next
    error.value = null
  } catch (cause) {
    if (mine === generation) {
      error.value = message(cause)
      missing.value = (cause as ApiError).status === 404
    }
  }
  if (mine === generation && batch.value?.running) timer = setTimeout(() => void poll(mine), 3000)
}

async function loadCohort(): Promise<void> {
  if (!batch.value) return
  const version = ++cohortVersion
  try {
    const next = await store.cohort(props.batchId, rankBy.value)
    if (version === cohortVersion) {
      cohort.value = next
      cohortError.value = null
    }
  } catch (cause) {
    if (version === cohortVersion) cohortError.value = message(cause)
  }
}

async function resume(level: number): Promise<void> {
  resuming.value = true
  const mine = generation
  try {
    const next = await store.resume(props.batchId, level)
    if (mine !== generation) return
    batch.value = next
    void poll(mine)
  } catch (cause) {
    if (mine === generation) error.value = message(cause)
  } finally {
    if (mine === generation) resuming.value = false
  }
}

watch(() => props.batchId, () => {
  generation++
  cohortVersion++
  batch.value = null
  cohort.value = null
  criteria.value = []
  error.value = null
  missing.value = false
  cohortError.value = null
  resuming.value = false
  void poll()
}, { immediate: true })
// The cohort changes when an item finishes and when the ranking changes.
watch([doneCount, rankBy, () => batch.value?.running], () => void loadCohort(), { immediate: true })
if (!review.programs.length) void review.loadPrograms()
onBeforeUnmount(() => { generation++; cohortVersion++; if (timer) clearTimeout(timer) })
</script>

<template>
  <PPage :crumbs="[{ label: 'Papers', to: '/review' }, { label: 'Batches', to: '/review/batches' }]" :title="batch?.label ?? 'Batch'" :hold="!batch && !error">
    <template v-if="batch" #meta>
      <span>{{ programName }}</span>
      <span>{{ roleLabel(batch.role) }}</span>
      <span>{{ batch.items.length }} {{ batch.items.length === 1 ? 'paper' : 'papers' }}</span>
      <span>{{ formatWhen(batch.createdAt) }}</span>
      <span class="pn-mono pn-faint">{{ batch.batchId }}</span>
    </template>
    <template v-if="cohort && ranked" #actions>
      <label class="rank">
        Rank by
        <select class="pn-input" :value="cohort.rankBy ?? ''" aria-label="Rank by" @change="router.replace({ query: { rank_by: ($event.target as HTMLSelectElement).value || undefined } })">
          <option v-for="c in shown" :key="c.criterionId" :value="c.criterionId">{{ c.title }}</option>
        </select>
      </label>
      <PButton v-if="resumable && doneCount" icon="export" :href="store.csvUrl(batchId, cohort.rankBy)">Export CSV</PButton>
    </template>
    <template v-if="cohort && doneCount && !resumable" #primary><PButton variant="primary" icon="export" :href="store.csvUrl(batchId, cohort.rankBy)">Export CSV</PButton></template>

    <p v-if="error && batch" class="err" role="alert">{{ error }}</p>
    <PGone v-if="missing && !batch" what="batch" :back="{ label: 'All batches', to: { name: 'review-batches' } }" untouched="Your other batches and papers are untouched." class="flat" />
    <PEmpty v-else-if="error && !batch" title="Could not load this batch" tone="bad" icon="alert" :retry="() => poll()" retry-label="Reload batch">{{ error }}</PEmpty>
    <PSkeleton v-else-if="!batch" :lines="8" />
    <div v-else class="body">
      <BatchProgress v-if="batch.running || batch.items.some((i) => i.status !== 'completed')" :batch="batch" :resuming="resuming" @resume="resume" />
      <section class="part" aria-labelledby="cohort-h">
        <header class="part-head">
          <h2 id="cohort-h">Cohort</h2>
          <template v-if="!cohort?.rows.length || ranked">
          <p>Ranked by {{ shown.find((c) => c.criterionId === cohort?.rankBy)?.title ?? 'the first criterion' }}, then by the other criteria. Choose a column to rank by it.</p>
          <p class="note">Every number comes from the run's ledger. Spread is how far the panel's final scores ended apart; a split names the criterion.</p>
          </template>
        </header>
        <PEmpty v-if="cohortError" title="Could not load the cohort" tone="bad" :retry="loadCohort" retry-label="Reload cohort">{{ cohortError }}</PEmpty>
        <PSkeleton v-else-if="!cohort" :lines="4" />
        <PEmpty v-else-if="!cohort.rows.length" title="No papers in this batch" icon="runs">Choose a folder of papers to start a new batch.<template #actions><PButton :to="{ name: 'review-batch-new' }">Start a batch</PButton></template></PEmpty>
        <PEmpty v-else-if="!ranked" title="Nothing to rank yet" icon="runs">{{ batch.running ? 'No paper has finished so far. Each one takes its place here when its panel is done.' : 'No paper finished. Resume the batch above to rank them.' }}</PEmpty>
        <CohortTable v-else :rows="cohort.rows" :criteria="shown" :rank-by="cohort.rankBy" :job-of="(k) => jobs.get(k) ?? null" @rank="(id) => router.replace({ query: { rank_by: id } })" />
      </section>
      <section v-if="cohort && Object.values(cohort.calibration).some((c) => Object.keys(c).length)" class="part" aria-labelledby="cal-h">
        <header class="part-head">
          <h2 id="cal-h">Calibration</h2>
          <p>How many finished papers received each decision value, so you can see whether the panel used the whole scale.</p>
        </header>
        <CalibrationChart :calibration="cohort.calibration" :criteria="shown" />
      </section>
    </div>
  </PPage>
</template>

<style scoped>
.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-rhythm);
}

.part-head {
  display: grid;
  gap: var(--pn-space-1);
  margin-bottom: var(--pn-space-4);
  padding-bottom: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border-strong);
}

.part-head h2 {
  margin: 0;
  font-size: var(--pn-text-lg);
}

.part-head p {
  margin: 0;
  max-width: var(--pn-reading-measure);
  color: var(--pn-text-muted);
}

.part-head .note {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.rank {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.rank .pn-input {
  width: auto;
}

.err {
  margin-bottom: var(--pn-space-4);
  color: var(--pn-danger);
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

@media (max-width: 600px) {
  .rank {
    flex-wrap: wrap;
    max-width: 100%;
  }

  .rank .pn-input {
    width: 100%;
    max-width: 100%;
  }
}
</style>
