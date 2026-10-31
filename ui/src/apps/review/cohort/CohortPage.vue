<script setup lang="ts">
// One batch: its progress while it runs, then the ranked cohort table, the
// calibration of each criterion, and the table as CSV.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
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
const resuming = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

const rankBy = computed(() => (typeof route.query.rank_by === 'string' ? route.query.rank_by : null))
const shown = computed(() => criteria.value.filter((c) => !cohort.value || cohort.value.criteria.includes(c.criterionId)))
const programName = computed(() => review.programs.find((p) => p.programId === batch.value?.programId)?.name ?? batch.value?.programId ?? '')
const jobs = computed(() => new Map((batch.value?.items ?? []).map((i) => [i.itemKey, i.jobId])))
const doneCount = computed(() => batch.value?.counts.completed ?? 0)

function message(cause: unknown): string {
  if (!(cause instanceof ApiError)) throw cause
  return cause.detail ?? cause.message
}

async function poll(): Promise<void> {
  if (timer) clearTimeout(timer)
  try {
    const next = await store.get(props.batchId)
    if (!criteria.value.length) criteria.value = await store.criteria(next.programId)
    batch.value = next
    error.value = null
  } catch (cause) {
    error.value = message(cause)
  }
  if (batch.value?.running) timer = setTimeout(() => void poll(), 3000)
}

async function loadCohort(): Promise<void> {
  try {
    cohort.value = await store.cohort(props.batchId, rankBy.value)
  } catch (cause) {
    error.value = message(cause)
  }
}

async function resume(level: number): Promise<void> {
  resuming.value = true
  try {
    batch.value = await store.resume(props.batchId, level)
    void poll()
  } catch (cause) {
    error.value = message(cause)
  } finally {
    resuming.value = false
  }
}

watch(() => props.batchId, () => void poll(), { immediate: true })
// The cohort changes when an item finishes and when the ranking changes.
watch([doneCount, rankBy, () => batch.value?.running], () => void loadCohort(), { immediate: true })
if (!review.programs.length) void review.loadPrograms()
onBeforeUnmount(() => timer && clearTimeout(timer))
</script>

<template>
  <PPage :crumbs="[{ label: 'Reviews', to: '/review' }, { label: 'Batches', to: '/review/batches' }]" :title="batch?.label ?? 'Batch'">
    <template v-if="batch" #meta>
      <span>{{ programName }}</span>
      <span>{{ roleLabel(batch.role) }}</span>
      <span>{{ batch.items.length }} submissions</span>
      <span>{{ formatWhen(batch.createdAt) }}</span>
      <span class="pn-mono pn-faint">{{ batch.batchId }}</span>
    </template>
    <template v-if="cohort" #actions>
      <label class="rank">
        Rank by
        <select class="pn-input" :value="cohort.rankBy ?? ''" aria-label="Rank by" @change="router.replace({ query: { rank_by: ($event.target as HTMLSelectElement).value || undefined } })">
          <option v-for="c in shown" :key="c.criterionId" :value="c.criterionId">{{ c.title }}</option>
        </select>
      </label>
      <PButton icon="export" :href="store.csvUrl(batchId, cohort.rankBy)">Download CSV</PButton>
    </template>

    <p v-if="error && batch" class="err" role="alert">{{ error }}</p>
    <PEmpty v-if="error && !batch" title="Could not load this batch" tone="bad" icon="alert">{{ error }}</PEmpty>
    <PSkeleton v-else-if="!batch" :lines="8" />
    <div v-else class="body">
      <BatchProgress v-if="batch.running || batch.items.some((i) => i.status !== 'completed')" :batch="batch" :resuming="resuming" @resume="resume" />
      <section aria-labelledby="cohort-h">
        <h2 id="cohort-h" class="rule">Cohort</h2>
        <p class="pn-muted note">
          Ranked by {{ shown.find((c) => c.criterionId === cohort?.rankBy)?.title ?? 'the first criterion' }}, then by the other criteria. Every number comes from the run's ledger.
          Spread is how far the panel's final scores ended apart; a split names the criterion.
        </p>
        <PSkeleton v-if="!cohort" :lines="4" />
        <PEmpty v-else-if="!cohort.rows.length" title="No submissions in this batch" icon="runs" />
        <CohortTable v-else :rows="cohort.rows" :criteria="shown" :rank-by="cohort.rankBy" :job-of="(k) => jobs.get(k) ?? null" @rank="(id) => router.replace({ query: { rank_by: id } })" />
      </section>
      <section v-if="cohort && Object.values(cohort.calibration).some((c) => Object.keys(c).length)" aria-labelledby="cal-h">
        <h2 id="cal-h" class="rule">Calibration</h2>
        <p class="pn-muted note">How many completed submissions received each decision value.</p>
        <CalibrationChart :calibration="cohort.calibration" :criteria="shown" />
      </section>
    </div>
  </PPage>
</template>

<style scoped>
.body {
  display: flex;
  flex-direction: column;
  gap: 40px;
}

.rule {
  font-size: var(--pn-text-lg);
  padding-top: 10px;
  border-top: 2px solid var(--pn-text);
  margin-bottom: 6px;
}

.note {
  font-size: var(--pn-text-sm);
  margin-bottom: 16px;
  max-width: var(--pn-reading-measure);
}

.rank {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-sm);
}

.rank .pn-input {
  width: auto;
}

.err {
  color: var(--pn-danger);
  margin-bottom: 16px;
}
</style>
