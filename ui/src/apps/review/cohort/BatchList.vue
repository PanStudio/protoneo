<script setup lang="ts">
// Every batch: what waits on you (a stopped batch to resume), what is at work
// now, then the history, newest first.
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PFirstTime, { type FirstStop } from '../../../kernel/ui/PFirstTime.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import PTally, { type TallyItem } from '../../../kernel/ui/PTally.vue'
import PVirtualList from '../../../kernel/ui/PVirtualList.vue'
import PWorking from '../../../kernel/ui/PWorking.vue'
import { roleLabel } from '../format'
import { useReviewStore } from '../store'
import BatchRow from './BatchRow.vue'
import { PHASE_WORDS, batchCount, batchPhase, batchTotal, type BatchPhase } from './batchState'
import type { Batch } from './model'
import { useBatchStore } from './store'

const batches = useBatchStore()
const FIRST_BATCH: FirstStop[] = [
  { who: 'you', label: 'Choose a program and a folder', body: 'Every PDF in the folder becomes one submission, read against the same criteria.' },
  { who: 'machines', label: 'A panel per paper', body: 'Panels take turns, as many at once as you allow. Each paper\u2019s answers rest on that paper alone.' },
  { who: 'you', label: 'Read the cohort table', body: 'Papers rank as their panels finish. Open any one to review it like a single paper.' },
]
const route = useRoute()
const review = useReviewStore()
const rows = shallowRef<Batch[] | null>(null)
const error = ref<string | null>(null)
const programName = (id: string) => review.programs.find((p) => p.programId === id)?.name ?? id
const toBatch = (b: Batch) => ({ name: 'review-batch', params: { batchId: b.batchId } })

const running = computed(() => (rows.value ?? []).filter((b) => batchPhase(b) === 'running'))
const stopped = computed(() => (rows.value ?? []).filter((b) => batchPhase(b) === 'stopped'))
const filter = computed(() => {
  const q = route.query.state
  return typeof q === 'string' && q in PHASE_WORDS ? (q as BatchPhase) : null
})
const shownRows = computed(() => (rows.value ?? []).filter((b) => !filter.value || batchPhase(b) === filter.value))
const tally = computed<TallyItem[]>(() => {
  const all = rows.value ?? []
  const count = (phase: BatchPhase): TallyItem => ({
    id: phase,
    value: all.filter((b) => batchPhase(b) === phase).length,
    label: phase === 'stopped' ? 'Stopped' : PHASE_WORDS[phase].label,
    tone: phase === 'stopped' ? 'you' : PHASE_WORDS[phase].tone,
    to: { query: filter.value === phase ? {} : { state: phase } },
    active: filter.value === phase,
    hint: filter.value === phase ? 'Show every batch' : `Show only these`,
  })
  return [
    count('stopped'),
    count('running'),
    count('done'),
    { id: 'papers', value: all.reduce((a, b) => a + (b.counts.completed ?? 0), 0), label: 'Papers reviewed', tone: 'muted' },
  ]
})

async function load(): Promise<void> {
  try {
    rows.value = await batches.list()
    error.value = null
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : String(cause)
  }
}

onMounted(() => {
  void load()
  if (!review.programs.length) void review.loadPrograms()
})
</script>

<template>
  <PPage title="Batches" :crumbs="[{ label: 'Papers', to: '/review' }]">
    <template v-if="!rows || rows.length" #lede>A batch puts one program over a whole folder of papers, then ranks them in a cohort table.</template>
    <template v-if="rows?.length" #primary>
      <PButton :variant="stopped.length ? 'secondary' : 'primary'" icon="plus" :to="{ name: 'review-batch-new' }">Start a batch</PButton>
    </template>

    <PEmpty v-if="error" title="Could not load batches" tone="bad" icon="alert">
      {{ error }}
      <template #actions><PButton size="sm" @click="load">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!rows" :lines="5" />
    <PFirstTime v-else-if="!rows.length" eyebrow="Your first batch" :stops="FIRST_BATCH" route-label="The route a batch walks">
      <template #title>A folder of papers, <em>one program</em>, one table.</template>
      For a venue's whole pile, or a course's submissions. Every paper gets its own panel under the same criteria, and you
      still review each one yourself.
      <template #actions>
        <PButton variant="primary" size="lg" icon="plus" :to="{ name: 'review-batch-new' }">Start a batch</PButton>
        <PButton variant="ghost" :to="{ name: 'review-queue' }">Review one paper instead</PButton>
      </template>
    </PFirstTime>
    <template v-else>
      <PDecision
        v-if="stopped.length"
        class="block"
        :title="stopped.length === 1 ? 'A batch stopped with papers unfinished' : `${stopped.length} batches stopped with papers unfinished`"
      >
        <p v-if="stopped.length === 1" class="lead">
          <RouterLink :to="toBatch(stopped[0]!)">{{ stopped[0]!.label }}</RouterLink>
          <span class="when">{{ batchCount(stopped[0]!) }}. Read what failed, then resume the rest.</span>
        </p>
        <template v-else>
          <p class="lead-in">Open a batch to read what failed, then resume the rest.</p>
          <ul class="asks">
            <li v-for="b in stopped" :key="b.batchId" class="ask pn-open-row">
              <span class="ink" aria-hidden="true" />
              <RouterLink class="name pn-cover" :to="toBatch(b)">{{ b.label }}</RouterLink>
              <span class="when pn-num">{{ batchCount(b) }}</span>
              <PIcon class="pn-chev" name="right" :size="16" />
            </li>
          </ul>
        </template>
        <template v-if="stopped.length === 1" #primary>
          <PButton variant="primary" icon-right="right" :to="toBatch(stopped[0]!)">Open to resume</PButton>
        </template>
      </PDecision>

      <section v-if="running.length" class="block" aria-labelledby="work-h">
        <h2 id="work-h" class="pn-eyebrow">At work now</h2>
        <ul class="work">
          <li v-for="b in running" :key="b.batchId" class="job pn-open-row">
            <span class="say">
              <RouterLink class="name pn-cover" :to="toBatch(b)">{{ b.label }}</RouterLink>
              <span class="when">{{ programName(b.programId) }} · {{ roleLabel(b.role) }}</span>
            </span>
            <PWorking
              inline
              :label="`Panels reviewing ${batchTotal(b)} papers`"
              :phase="`${b.concurrency ?? 1} at a time`"
              :since="b.createdAt"
              :done="b.counts.completed ?? 0"
              :total="batchTotal(b)"
            />
            <PIcon class="pn-chev" name="right" :size="16" />
          </li>
        </ul>
      </section>
      <PDecision v-else-if="!stopped.length" class="block" state="done" eyebrow="Idle" compact title="No batch is at work">
        Start one to review a folder of papers under one program. Every batch so far is below.
      </PDecision>

      <section class="block" aria-labelledby="hist-h">
        <h2 id="hist-h" class="pn-sr-only">{{ filter ? PHASE_WORDS[filter].label : 'Every batch' }}</h2>
        <PTally :items="tally" label="Batches by state; choose one to filter" class="tally" />
        <p v-if="filter && !shownRows.length" class="none">No batch is {{ PHASE_WORDS[filter].label.toLowerCase() }}. <RouterLink :to="{ query: {} }">Show every batch</RouterLink></p>
        <div role="list" class="history">
          <PVirtualList :items="shownRows" :estimate-size="76" :key-of="(b) => b.batchId">
            <template #default="{ item: b }">
              <BatchRow :batch="b" :program="programName(b.programId)" :role="roleLabel(b.role)" />
            </template>
          </PVirtualList>
        </div>
      </section>
    </template>
  </PPage>
</template>

<style scoped>
.block + .block {
  margin-top: var(--pn-rhythm);
}

.lead {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
}

.lead a {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  font-weight: 550;
}

.lead-in {
  margin: 0 0 var(--pn-space-2);
}

.asks,
.work {
  margin: 0;
  padding: 0;
  list-style: none;
}

.ask {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: baseline;
  gap: var(--pn-space-3);
  padding: var(--pn-space-2) 0;
  border-top: 1px solid var(--pn-ink-soft);
}

.ink {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--pn-ink);
}

.name {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  font-weight: 550;
  overflow-wrap: anywhere;
}

.name:hover {
  text-decoration: none;
}

.when {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.pn-eyebrow {
  margin-bottom: var(--pn-space-2);
}

.job {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(240px, 40%) auto;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-gutter);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.tally {
  margin-bottom: var(--pn-space-4);
}

.none {
  color: var(--pn-text-muted);
}

.history {
  container-type: inline-size;
  border-top: 1px solid var(--pn-border-strong);
}

@media (max-width: 600px) {
  .job {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .job > :deep(.pn-working),
  .job > :nth-child(2) {
    grid-column: 1;
  }

  .job .pn-chev {
    grid-column: 2;
    grid-row: 1 / span 2;
  }
}
</style>
