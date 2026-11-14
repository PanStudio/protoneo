<script setup lang="ts">
// Every review job, grouped by whose move it is: the panel waiting for an
// answer first, then runs still with the panel, then stopped runs, then the
// finished ones. Filters narrow the list by title, program, role and state.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import { fullLabel, shortLabel } from '../../kernel/record/label'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { useQueryRef } from '../../kernel/ui/queryRef'
import { formatWhen } from '../../kernel/ui/status'
import { ROLES, type Job } from './api'
import { JOB_STATE_LABELS, jobStatus, jobWords, roleLabel, stateWord } from './format'
import { useReviewStore } from './store'
import { useProgramsStore } from './programs/store'

const review = useReviewStore()
const programs = useProgramsStore()
const error = ref<string | null>(null)
const loading = ref(true)
const router = useRouter()
const q = useQueryRef('q')
const program = useQueryRef('program')
const role = useQueryRef('role')
const state = useQueryRef('state')

const STATES = JOB_STATE_LABELS
const GROUPS = [
  { id: 'yours', title: 'Waiting on you', lede: 'The panel stopped for your answer, or the run is paused. Open one to go on.', labels: ['Waiting on you', 'Paused'] },
  { id: 'panel', title: 'With the panel', lede: 'The machines are deliberating or writing the report. Nothing is needed from you yet.', labels: ['Queued', 'Deliberating', 'Writing report'] },
  { id: 'stopped', title: 'Stopped', lede: 'The run or its report did not finish. Open one to see why.', labels: ['Run failed', 'Report failed', 'Report incomplete', 'Cancelled'] },
  { id: 'done', title: 'Panel finished', lede: 'The panel has written its report. Your review starts from its draft.', labels: ['Report ready', 'Completed'] },
]
const programName = (id: string) => programs.all.find((p) => p.program_id === id)?.name ?? id
const scale = (pid: string, cid: string) => programs.all.find((p) => p.program_id === pid)?.criteria.find((c) => c.criterion_id === cid)?.scale
const to = (j: Job) => ({ name: 'review-job', params: { jobId: j.jobId } })
const started = (iso: string) => formatWhen(iso).replace(/^(Today|Yesterday)/, (w) => w.toLowerCase())
const groupOf = (j: Job) => GROUPS.find((g) => g.labels.includes(jobStatus(j).label))?.id ?? 'panel'

const rows = computed(() =>
  review.jobs.filter((j) => {
    if (q.value && !j.title.toLowerCase().includes(q.value.toLowerCase())) return false
    if (program.value && j.programId !== program.value) return false
    if (role.value && j.role !== role.value) return false
    if (state.value && jobStatus(j).label !== state.value) return false
    return true
  }),
)
const groups = computed(() => GROUPS.map((g) => ({ ...g, items: rows.value.filter((j) => groupOf(j) === g.id) })).filter((g) => g.items.length))
const filtered = computed(() => !!(q.value || program.value || role.value || state.value))
const waiting = computed(() => review.jobs.filter((j) => j.runStatus === 'awaiting_human'))
const firstWaiting = computed(() => waiting.value[0] ?? null)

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
function clearFilters(): void { void router.replace({ query: {} }) }
onMounted(load)
</script>

<template>
  <PPage class="pn-print-wide" title="All reviews" :crumbs="[{ label: 'Papers', to: '/review' }]">
    <template #meta>
      <span v-if="review.jobs.length">{{ review.jobs.length }} reviews<template v-if="waiting.length"> · {{ waiting.length }} waiting on you</template></span>
      <RouterLink :to="{ name: 'review-compare' }">Compare papers</RouterLink>
    </template>
    <template #actions>
      <PButton icon="runs" :to="{ name: 'review-batches' }">Batches</PButton>
    </template>
    <template v-if="loading || review.jobs.length" #primary>
      <PButton :variant="firstWaiting ? 'secondary' : 'primary'" icon="plus" :to="{ name: 'review-new' }">Add papers</PButton>
    </template>

    <div class="reviews">
      <PDecision
        v-if="firstWaiting"
        :title="waiting.length === 1 ? 'The panel waits for your answer' : `${waiting.length} panels wait for your answer`"
      >
        On <cite class="pn-source-title">{{ firstWaiting.title }}</cite><template v-if="waiting.length > 1"> and {{ waiting.length - 1 }} more</template>,
        the panel stopped and asked you something. It goes on once you reply.
        <template #primary><PButton variant="primary" icon="right" :to="to(firstWaiting)">Open the review</PButton></template>
      </PDecision>

      <div class="filters" role="search" aria-label="Filter reviews">
        <label class="search">
          <PIcon name="search" :size="16" />
          <input v-model="q" class="pn-input" type="search" placeholder="Filter by title" aria-label="Filter by title" />
        </label>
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
          <option v-for="s in STATES" :key="s" :value="s">{{ stateWord(s) }}</option>
        </select>
      </div>
      <p v-if="filtered && review.jobs.length" class="shown">
        <span role="status">Showing <b class="pn-num">{{ rows.length }}</b> of {{ review.jobs.length }}</span>
        <PButton size="sm" variant="ghost" icon="close" @click="clearFilters">Clear filters</PButton>
      </p>

      <PEmpty v-if="error" title="Could not load reviews" tone="bad" icon="alert" :retry="load" retry-label="Reload reviews">
        {{ error }}
      </PEmpty>
      <PSkeleton v-else-if="loading && !review.jobs.length" :lines="6" />
      <PEmpty v-else-if="!review.jobs.length" title="No reviews yet" icon="document">
        Add a paper to start a panel under one program.
        <template #actions><PButton variant="primary" :to="{ name: 'review-new' }">Add papers</PButton></template>
      </PEmpty>
      <PEmpty v-else-if="!rows.length && filtered" title="No reviews match these filters" icon="search">Try a different title, program, role, or state.<template #actions><PButton @click="clearFilters">Clear filters</PButton></template></PEmpty>
      <template v-else>
      <section v-for="g in groups" :key="g.id" class="group" :aria-labelledby="`h-${g.id}`">
        <header class="pn-section-head">
          <div>
            <h2 :id="`h-${g.id}`">{{ g.title }}</h2>
            <span class="count pn-num">{{ g.items.length }}</span>
            <p>{{ g.lede }}</p>
          </div>
        </header>
        <div class="cols" aria-hidden="true">
          <span>Paper</span>
          <span><span class="pn-sign pn-sign--pencil" />Panel decisions</span>
          <span>State</span>
        </div>
        <ul class="rows" role="list">
          <li v-for="j in g.items" :key="j.jobId" :class="['row', 'pn-open-row', { yours: g.id === 'yours' }]">
            <div class="what">
              <RouterLink class="title pn-source-title pn-cover" :to="to(j)">{{ j.title }}</RouterLink>
              <p class="meta">
                <span>{{ programName(j.programId) }}</span>
                <span>{{ roleLabel(j.role) }}</span>
                <span v-if="j.createdAt">Started {{ started(j.createdAt) }}</span>
              </p>
            </div>
            <div class="panel" role="group" :aria-label="`Panel decisions on ${j.title}`">
              <template v-if="j.decisions.length">
                <span class="cells">
                  <PScoreCell v-for="d in j.decisions" :key="d.criterionId" :value="d.value" :min="scale(j.programId, d.criterionId)?.min ?? undefined" :max="scale(j.programId, d.criterionId)?.max ?? undefined" size="sm" :title="d.title" />
                </span>
                <span v-if="j.decisions[0]?.label" class="lbl" :title="fullLabel(j.decisions[0].label)">{{ shortLabel(j.decisions[0].label) }}</span>
              </template>
              <span v-else class="none">{{ g.id === 'stopped' ? 'No decisions' : 'No decisions yet' }}</span>
            </div>
            <div class="state">
              <PWorking v-if="g.id === 'panel'" inline :label="jobStatus(j).label" :state="jobStatus(j).label === 'Queued' ? 'queued' : 'working'" />
              <PStatus v-else wrap :status="jobWords(j).status" :label="jobWords(j).label" />
            </div>
            <PIcon name="right" :size="16" class="pn-chev" />
          </li>
        </ul>
      </section>
      </template>
    </div>
  </PPage>
</template>

<style scoped>
.reviews {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  container: reviews / inline-size;
}

/* The filters sit on one ruled line, the search taking what the selects leave. */
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
  margin-bottom: calc(-1 * var(--pn-space-3));
}

.filters .pn-input {
  width: auto;
  min-width: 150px;
}

.search {
  position: relative;
  flex: 1 1 260px;
  display: flex;
  align-items: center;
}

.search > :first-child {
  position: absolute;
  left: 12px;
  color: var(--pn-text-faint);
  pointer-events: none;
}

.search .pn-input {
  width: 100%;
  padding-left: 36px;
}

.shown {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  margin: 0 0 calc(-1 * var(--pn-space-4));
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.shown b {
  color: var(--pn-text);
  font-weight: 600;
}

.group {
  display: flex;
  flex-direction: column;
}

.count {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.cols,
.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 300px) 150px 16px;
  gap: var(--pn-space-5);
}

.cols {
  padding: var(--pn-space-3) 0 var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-label-size);
  font-weight: 550;
  color: var(--pn-text-faint);
}

.cols > span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.rows {
  margin: 0;
  padding: 0;
  list-style: none;
}

.row {
  align-items: start;
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

/* The panel waits on these: the human's ink runs down the row's edge. */
.row.yours {
  box-shadow: inset 2px 0 0 var(--pn-ink);
  padding-left: var(--pn-space-3);
}

.what {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.title {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  line-height: 1.3;
  text-wrap: pretty;
  overflow-wrap: anywhere;
}

.title:hover {
  text-decoration: none;
  color: var(--pn-accent);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-3);
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.meta > span + span::before {
  content: '·';
  margin-right: var(--pn-space-3);
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding-top: 2px;
}

.cells {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
}

.lbl {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--pn-text-sm);
  color: var(--pn-pencil-text);
}

.none {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

cite {
  font-style: normal;
}

.state {
  padding-top: 4px;
  font-size: var(--pn-text-sm);
}

.pn-chev {
  align-self: center;
}

@container reviews (max-width: 760px) {
  .cols {
    display: none;
  }

  .row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: var(--pn-space-3) var(--pn-space-4);
  }

  .what {
    grid-column: 1 / -1;
  }

  .panel {
    grid-column: 1;
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px var(--pn-space-3);
    padding-top: 0;
  }

  .state {
    grid-column: 2;
    justify-self: end;
    align-self: center;
    padding-top: 0;
  }

  .pn-chev {
    display: none;
  }

  .filters .pn-input {
    flex: 1 1 140px;
    min-width: 0;
  }

  .lbl {
    white-space: normal;
  }
}
</style>
