<script setup lang="ts">
// Every run on this server, for any application. The page answers what the
// machines are doing and what waits on you: runs waiting on your answer lead
// in ink, then what is at work now, then a tally of every state that is also
// the filter (route query `status`), then the history as ruled rows.
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppsStore } from '../stores/apps'
import { useRunStore } from '../stores/run'
import { useRunsStore } from '../stores/runs'
import { useToastsStore } from '../stores/toasts'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import PEmpty from '../ui/PEmpty.vue'
import PIcon from '../ui/PIcon.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PTally, { type TallyItem } from '../ui/PTally.vue'
import PWorking from '../ui/PWorking.vue'
import { formatWhen } from '../ui/status'
import type { RunInfo } from './adapters'
import RunRow from './RunRow.vue'
import { TALLY_STATES, countRuns, keepCounts, keptCounts } from './runsTally'

const runs = useRunsStore()
const apps = useAppsStore()
const toasts = useToastsStore()
const route = useRoute()
const router = useRouter()

const statusQ = computed(() => (typeof route.query.status === 'string' ? route.query.status : ''))
const appQ = computed(() => (typeof route.query.app === 'string' ? route.query.app : ''))
const appLabel = (name: string) => apps.all.find((a) => a.name === name)?.label ?? name
const ofApp = (list: readonly RunInfo[]) => (appQ.value ? list.filter((r) => r.app === appQ.value) : list)

const waiting = computed(() => ofApp(runs.waiting))
const paused = computed(() => (statusQ.value ? [] : runs.items.filter((r) => r.status === 'paused')))
const atWork = computed(() => [...ofApp(runs.active), ...paused.value])
const counts = computed(() => keptCounts(appQ.value))
const filtered = computed(() => !!(statusQ.value || appQ.value))
const toRun = (r: RunInfo) => ({ name: 'run', params: { runId: r.runId } })

// Until a list is read its count is unknown, not zero.
function countOf(id: string): number | null {
  if (id === 'awaiting_human') return runs.read.waiting ? waiting.value.length : null
  if (id === 'running') return runs.read.active ? ofApp(runs.active).length : null
  if (statusQ.value === id && runs.status === 'ready' && !runs.nextCursor) return runs.items.length
  return counts.value ? (counts.value.byStatus[id] ?? 0) : null
}

const tally = computed<TallyItem[]>(() => {
  const partial = counts.value?.partial ? `Counted over the newest ${counts.value.total} runs.` : undefined
  const all: TallyItem = { id: 'all', value: counts.value?.total ?? null, label: 'All runs', to: { query: { ...route.query, status: undefined } }, active: !statusQ.value, hint: partial }
  const states = TALLY_STATES.filter((s) => !s.quiet || statusQ.value === s.id || (countOf(s.id) ?? 0) > 0).map((s) => ({
    id: s.id,
    value: countOf(s.id),
    label: s.label,
    tone: s.tone,
    to: { query: { ...route.query, status: statusQ.value === s.id ? undefined : s.id } },
    active: statusQ.value === s.id,
    hint: partial,
  }))
  return [...states, all]
})

function remember(): void {
  if (runs.status === 'ready' && !runs.filters.status && (runs.filters.app ?? '') === appQ.value) keepCounts(appQ.value, countRuns(runs.items, !!runs.nextCursor))
}

async function apply(): Promise<void> {
  const app = appQ.value || undefined
  const status = statusQ.value || undefined
  void runs.loadWaiting()
  void runs.loadActive()
  // A filtered list cannot count the other states; read the whole list once first.
  if (status && !keptCounts(appQ.value)) {
    await runs.load({ app })
    remember()
  }
  await runs.load({ app, status })
  remember()
}

async function resume(runId: string): Promise<void> {
  const store = useRunStore(runId)
  await store.control('resume')
  if (store.actionError) toasts.push(store.actionError.message, 'bad')
  else {
    toasts.push('Resumed run', 'ok')
    void apply()
  }
}

function pickApp(event: Event): void {
  const app = (event.target as HTMLSelectElement).value
  void router.replace({ query: { ...route.query, app: app || undefined } })
}

watch([statusQ, appQ], () => void apply())
watch(() => runs.items, remember)
onMounted(() => {
  void apply()
  if (apps.status === 'idle') void apps.load()
})
</script>

<template>
  <PPage class="pn-print-wide" title="Runs">
    <template #lede>What the machines are doing, what waits on you, and every run before.</template>
    <template v-if="apps.all.length > 1" #actions>
      <select class="pn-input app" :value="appQ" aria-label="Application" @change="pickApp">
        <option value="">All applications</option>
        <option v-for="a in apps.all" :key="a.name" :value="a.name">{{ a.label }}</option>
      </select>
    </template>

    <PDecision
      v-if="waiting.length"
      :title="waiting.length === 1 ? 'A run waits on your answer' : `${waiting.length}${runs.waitingMore ? '+' : ''} runs wait on your answer`"
      class="block"
    >
      <p v-if="waiting.length === 1" class="lead">
        <RouterLink class="pn-source-title" :to="toRun(waiting[0]!)">{{ waiting[0]!.title || waiting[0]!.runId }}</RouterLink>
        <span class="when">{{ appLabel(waiting[0]!.app) }} · waiting since {{ formatWhen(waiting[0]!.startedAt ?? waiting[0]!.createdAt) }}</span>
      </p>
      <template v-else>
        <p class="lead-in">The panel holds until you answer. Oldest first.</p>
        <ul class="asks">
          <li v-for="r in [...waiting].reverse()" :key="r.runId" class="ask pn-open-row">
            <span class="ink" aria-hidden="true" />
            <RouterLink class="name pn-source-title pn-cover" :to="toRun(r)">{{ r.title || r.runId }}</RouterLink>
            <span class="when">{{ appLabel(r.app) }} · {{ formatWhen(r.startedAt ?? r.createdAt) }}</span>
            <PIcon class="pn-chev" name="right" :size="16" />
          </li>
        </ul>
      </template>
      <template v-if="waiting.length === 1" #primary>
        <PButton variant="primary" icon-right="right" :to="toRun(waiting[0]!)">Answer turn</PButton>
      </template>
    </PDecision>

    <section v-if="atWork.length" class="block" aria-labelledby="work-h">
      <h2 id="work-h" class="pn-eyebrow">At work now</h2>
      <ul class="work">
        <li v-for="r in atWork" :key="r.runId" class="job pn-open-row">
          <RouterLink class="name pn-source-title pn-cover" :to="toRun(r)">{{ r.title || r.runId }}</RouterLink>
          <PWorking
            inline
            :label="r.status === 'paused' ? 'Paused by you' : `${appLabel(r.app)} panel at work`"
            :state="r.status === 'paused' ? 'queued' : 'working'"
            :phase="typeof r.usage.turns === 'number' ? `${r.usage.turns} turns so far` : null"
            :since="r.status === 'paused' ? null : (r.startedAt ?? r.createdAt)"
          />
          <PButton v-if="r.status === 'paused'" size="sm" icon="play" @click="resume(r.runId)">Resume run</PButton>
          <PIcon v-else class="pn-chev" name="right" :size="16" />
        </li>
      </ul>
    </section>

    <PDecision v-else-if="!waiting.length && runs.status === 'ready' && !filtered" state="done" eyebrow="Idle" compact class="block" title="No run is at work">
      Runs start when an application starts a deliberation. Every one so far is below.
    </PDecision>

    <section class="block" aria-labelledby="hist-h">
      <h2 id="hist-h" class="pn-sr-only">Every run</h2>
      <PTally :items="tally" label="Runs by state; pick one to show only those" class="tally" />
      <p v-if="counts?.partial" class="pn-faint partial">Counts cover the newest {{ counts.total }} runs; older ones load below.</p>

      <PEmpty v-if="runs.status === 'error'" title="Could not load runs" tone="bad" :retry="apply">
        {{ runs.error?.message }}
      </PEmpty>
      <PSkeleton v-else-if="runs.status === 'loading' && !runs.items.length" :lines="6" />
      <PEmpty v-else-if="!runs.items.length" :title="filtered ? 'No runs in this state' : 'No runs yet'">
        <template v-if="filtered">Pick another state in the tally, or show all runs.</template>
        <template v-else>Runs appear here once an application starts a deliberation.</template>
        <template v-if="filtered" #actions><PButton size="sm" :to="{ query: {} }">Show all runs</PButton></template>
      </PEmpty>
      <ul v-else class="history">
        <li class="cols" aria-hidden="true"><span>Run</span><span>State</span><span>Started</span><span class="n">Ran for</span><span class="n">Tokens</span><span /></li>
        <RunRow v-for="r in runs.items" :key="r.runId" :run="r" :app="appLabel(r.app)">
          <PButton v-if="r.status === 'paused'" size="sm" icon="play" @click="resume(r.runId)">Resume run</PButton>
          <PButton v-else-if="r.status === 'awaiting_human'" size="sm" :to="toRun(r)">Answer turn</PButton>
        </RunRow>
      </ul>
      <PButton v-if="runs.nextCursor" class="more" :loading="runs.status === 'loading'" @click="runs.loadMore()">Load older runs</PButton>
    </section>
  </PPage>
</template>

<style scoped>
.block + .block {
  margin-top: var(--pn-rhythm);
}

.app {
  width: auto;
  min-width: 180px;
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
}

.when {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.lead-in {
  margin: 0 0 var(--pn-space-2);
}

.asks,
.work,
.history {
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
  overflow-wrap: anywhere;
}

.name:hover {
  text-decoration: none;
}

.job {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(240px, 40%) auto;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-gutter);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.job:first-child {
  border-top: 1px solid var(--pn-border-strong);
}

.tally {
  margin-bottom: var(--pn-space-2);
}

.partial {
  margin: 0 0 var(--pn-space-3);
  font-size: var(--pn-text-xs);
}

/* The history is a ledger: one set of columns down every run, heads held under the drive bar. */
.history {
  display: grid;
  grid-template-columns: minmax(min(12rem, 100%), 1fr) fit-content(17rem) max-content max-content max-content max-content;
  column-gap: var(--pn-gutter);
  margin-top: var(--pn-space-2);
}

.cols {
  position: sticky;
  top: var(--pn-above, 0px);
  z-index: 1;
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  padding: var(--pn-space-2) 0;
  background: var(--pn-grain) var(--pn-bg);
  box-shadow: inset 0 -1px 0 var(--pn-border-strong);
  font-size: var(--pn-label-size);
  font-weight: 500;
  color: var(--pn-text-faint);
  white-space: nowrap;
}

.cols .n {
  text-align: right;
}

.more {
  margin-top: var(--pn-space-5);
}

@container shell-main (max-width: 760px) {
  .history {
    display: block;
  }

  .cols {
    display: none;
  }
}

@container shell-main (max-width: 700px) {
  .job,
  .ask {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .ask .ink,
  .ask .pn-chev {
    display: none;
  }

  .job :deep(.pn-working) {
    grid-column: 1 / -1;
  }

  .app {
    width: 100%;
  }
}
</style>
