<script setup lang="ts">
// Reviews under one program side by side: each submission's decisions as
// score cells, sortable by any criterion, exportable as CSV for a gradebook
// or a lab sheet. Ranking with uncertainty and calibration need ensembles
// (S3.10); this view states that rather than inventing a spread.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PField from '../../kernel/ui/PField.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { compareDecisions, decisionsCsv } from './cohort/comparison'
import CompareGrid from './CompareGrid.vue'
import { useReviewStore } from './store'
import { useProgramsStore } from './programs/store'
import { jobStage } from './queue/papers'
import { saveFile } from './worksheet/saveFile'

const review = useReviewStore()
const route = useRoute()
const router = useRouter()
const programId = ref(typeof route.query.program === 'string' ? route.query.program : '')
const sortBy = ref<string | null>(null)
const programs = useProgramsStore()
const loading = ref(true)
const error = ref<string | null>(null)
const program = computed(() => programs.all.find((p) => p.program_id === programId.value))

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
const undecided = computed(() => review.jobs.filter((j) => j.programId === programId.value && !j.decisions.length))
const pending = computed(() => undecided.value.length)
// A stopped review is not with the panel, so it is counted apart.
const undecidedSay = computed(() => {
  const stopped = undecided.value.filter((j) => jobStage(j) === 'failed').length
  const going = pending.value - stopped
  const reviews = (n: number) => `${n} ${n === 1 ? 'review' : 'reviews'} under this program`
  const with_ = `${going === 1 ? 'is' : 'are'} still with the panel or waiting on you`
  const halted = `stopped before ${stopped === 1 ? 'its' : 'their'} panel wrote decisions`
  if (!stopped) return `${reviews(going)} ${with_}. Each gets a row here once its panel writes decisions.`
  if (!going) return `${reviews(stopped)} ${halted}. Start ${stopped === 1 ? 'it' : 'one'} again from its paper to give it a row here.`
  return `${reviews(going)} ${with_}, and ${stopped} ${halted}. Each gets a row here once its panel writes them.`
})

function csv(): void {
  saveFile(`${programId.value}-decisions.csv`, new Blob([decisionsCsv(rows.value, criteria.value)], { type: 'text/csv;charset=utf-8' }))
}
async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    await Promise.all([review.loadJobs(), programs.list()])
    if (review.error) error.value = review.error.detail ?? review.error.message
    if (!programId.value) programId.value = (review.jobs.find((j) => j.decisions.length) ?? review.jobs[0])?.programId ?? programs.all[0]?.program_id ?? ''
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.detail ?? cause.message : String(cause)
  } finally {
    loading.value = false
  }
}

watch(programId, (p) => void router.replace({ query: p ? { program: p } : {} }))
onMounted(load)
</script>

<template>
  <PPage class="pn-print-wide" title="Compare papers" :crumbs="[{ label: 'Papers', to: '/review' }]">
    <template #meta>The panel's decisions on every paper under one program, side by side.</template>
    <template #primary>
      <!-- Held in place until there are rows, so the header does not grow under you when they land. -->
      <PButton variant="primary" icon="export" :disabled="!rows.length || loading || !!error" @click="csv">Download CSV</PButton>
    </template>

    <div class="compare">
      <div class="controls">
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
      </div>

      <PEmpty v-if="error" title="Could not load decisions" tone="bad" :retry="load" retry-label="Reload decisions">{{ error }}</PEmpty>
      <PSkeleton v-else-if="loading" :lines="6" />
      <PEmpty v-else-if="!programId" title="No program selected" icon="program">Compare papers within one program, where criteria and scales match.</PEmpty>
      <PEmpty v-else-if="!rows.length && !pending" title="No papers under this program yet" icon="document">
        Add papers to {{ program?.name ?? 'this program' }}. Each one gets a row here, its panel's decisions side by side, as its panel finishes.
        <template #actions><PButton variant="primary" icon="plus" :to="{ name: 'review-new', query: { program: programId } }">Add papers</PButton></template>
      </PEmpty>
      <PEmpty v-else-if="!rows.length" title="No decisions yet" icon="document">
        {{ undecidedSay }}
        <template #actions><PButton :to="{ name: 'review-queue', query: { program: programId } }">Open papers</PButton></template>
      </PEmpty>
      <section v-else class="sheet" aria-labelledby="compare-h">
        <header class="pn-section-head">
          <div>
            <h2 id="compare-h">{{ program?.name ?? programId }}</h2>
            <span class="count pn-num">{{ rows.length }} {{ rows.length === 1 ? 'paper' : 'papers' }} · {{ criteria.length }} {{ criteria.length === 1 ? 'criterion' : 'criteria' }}</span>
            <p v-if="pending">{{ pending }} more {{ pending === 1 ? 'review has' : 'reviews have' }} no decisions yet.</p>
          </div>
        </header>
        <p class="lede">
          <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
          Each cell is the panel's decision on one criterion, coloured by where it sits on that criterion's scale.
          Sort by any criterion with the menu above or its column head.
        </p>
        <CompareGrid v-model:sort-by="sortBy" :rows="rows" :criteria="criteria" :program="program" />
        <p class="note">
          These are recorded panel decisions, not confidence intervals. Open a paper for its cruxes and evidence, or a batch for cohort spread and calibration.
        </p>
      </section>
    </div>
  </PPage>
</template>

<style scoped>
.lede .pn-sign {
  margin-right: 6px;
  vertical-align: -1px;
}

.compare {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  container: compare / inline-size;
}

.controls {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: var(--pn-space-3) var(--pn-space-4);
}

.controls .pn-field {
  flex: 0 1 320px;
}

.controls .pn-input {
  width: 100%;
}

.sheet {
  display: flex;
  flex-direction: column;
}

.count {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.lede {
  margin: var(--pn-space-3) 0 var(--pn-space-4);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.note {
  margin: var(--pn-space-5) 0 0;
  max-width: 80ch;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

@container compare (max-width: 640px) {
  .controls .pn-field {
    flex-basis: 100%;
  }
}
</style>
