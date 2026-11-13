<script setup lang="ts">
// Kernel home: each served app contributes its own panel (primary action,
// recent work), the kernel adds readiness and runs that need attention.
import { computed, defineAsyncComponent, onMounted } from 'vue'
import SetupChecklist from '../setup/SetupChecklist.vue'
import { useAppsStore } from '../stores/apps'
import { useRunsStore } from '../stores/runs'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PProgress from '../ui/PProgress.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStatus from '../ui/PStatus.vue'
import PTally, { type TallyItem } from '../ui/PTally.vue'
import { runWords } from '../run/display'
import { formatWhen } from '../ui/status'

const appsStore = useAppsStore()
const runs = useRunsStore()

const panels = computed(() =>
  appsStore.nav.filter((a) => a.home).map((a) => ({ name: a.name, component: defineAsyncComponent(a.home!) })),
)
// Runs waiting for a human come first, from their own query, so a long run
// history never pushes them out of view. A run you paused is yours too; a run
// that stopped on its own is listed apart, so "Needs you" means you.
const attention = computed(() => {
  const waiting = runs.waiting
  const ids = new Set(waiting.map((r) => r.runId))
  const paused = runs.items.filter((r) => !ids.has(r.runId) && r.status === 'paused')
  return [...waiting, ...paused].slice(0, 6)
})
const stopped = computed(() => runs.items.filter((r) => ['failed', 'interrupted'].includes(r.status)).slice(0, 4))
const running = computed(() => runs.items.filter((r) => r.status === 'running').slice(0, 6))
const today = new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date())
// The state of the panel in four counts. Stopped and finished are read from
// the latest page of runs; when there are older runs the count says so.
const tally = computed<TallyItem[]>(() => {
  const known = runs.status === 'ready' || runs.items.length > 0
  const count = (states: string[]) => (known ? runs.items.filter((r) => states.includes(r.status)).length : null)
  const partial = runs.nextCursor ? `Of the latest ${runs.items.length} runs` : undefined
  return [
    { id: 'you', value: known ? attention.value.length : null, label: 'Waiting on you', tone: 'you', to: { name: 'runs', query: { status: 'awaiting_human' } } },
    { id: 'live', value: count(['running']), label: 'At work', tone: 'live', to: { name: 'runs', query: { status: 'running' } } },
    { id: 'stopped', value: count(['failed', 'interrupted']), label: 'Stopped', tone: 'bad', hint: partial, to: { name: 'runs', query: { status: 'failed' } } },
    { id: 'done', value: count(['completed']), label: 'Finished', tone: 'ok', hint: partial, to: { name: 'runs', query: { status: 'completed' } } },
  ]
})

onMounted(() => {
  // A filtered list left behind by the runs page would skew the counts.
  if (runs.status === 'idle' || runs.filters.status || runs.filters.app) void runs.load({})
  void runs.loadWaiting()
})
</script>

<template>
  <PPage title="Home">
    <template #meta>{{ today }}</template>
    <template #lede>What is waiting for you comes first; what the panel is doing sits alongside.</template>
    <div class="home">
      <div class="main">
        <div id="setup-checklist"><SetupChecklist /></div>
        <PSkeleton v-if="appsStore.status === 'loading' || appsStore.status === 'idle'" :lines="6" />
        <PEmpty v-else-if="appsStore.status === 'error'" title="Could not load applications" tone="bad" icon="alert">
          {{ appsStore.error?.message }}
          <template #actions><PButton size="sm" @click="appsStore.load()">Retry</PButton></template>
        </PEmpty>
        <PEmpty v-else-if="panels.length === 0" title="No application is enabled on this server" icon="app">
          Runs and sources are still available from the sidebar.
        </PEmpty>
        <div v-else class="apps">
          <div v-for="p in panels" :key="p.name" class="app"><component :is="p.component" /></div>
        </div>
      </div>
      <aside :class="['side', { urgent: attention.length }]" aria-label="The panel">
        <section aria-labelledby="tally-h">
          <h2 id="tally-h" class="pn-eyebrow">The panel</h2>
          <PTally :items="tally" label="Runs by state" class="tally" />
        </section>
        <PEmpty v-if="runs.error" title="Could not load activity" tone="bad">{{ runs.error.message }}</PEmpty>
        <section v-if="attention.length" class="list" aria-labelledby="att-h">
          <div class="section-head"><h2 id="att-h">Needs you</h2><RouterLink :to="{ name: 'runs', query: { status: 'awaiting_human' } }">All waiting</RouterLink></div>
          <div v-for="r in attention" :key="r.runId" class="att pn-open-row">
            <RouterLink :to="`/runs/${r.runId}`" class="t pn-cover">{{ r.title || r.runId }}</RouterLink>
            <span class="m"><PStatus :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" /><span class="when">{{ formatWhen(r.createdAt) }}</span></span>
          </div>
        </section>
        <section v-if="running.length" class="list" aria-labelledby="running-h">
          <div class="section-head"><h2 id="running-h">At work</h2></div>
          <div v-for="r in running" :key="r.runId" class="att pn-open-row">
            <RouterLink :to="`/runs/${r.runId}`" class="t pn-cover">{{ r.title || r.runId }}</RouterLink>
            <PProgress label="In progress" :current="r.startedAt ? `Started ${formatWhen(r.startedAt)}` : undefined" />
          </div>
        </section>
        <section v-if="stopped.length" class="list" aria-labelledby="stopped-h">
          <div class="section-head"><h2 id="stopped-h">Stopped runs</h2><RouterLink :to="{ name: 'runs', query: { status: 'failed' } }">All stopped</RouterLink></div>
          <div v-for="r in stopped" :key="r.runId" class="att is-quiet pn-open-row" :title="runWords(r.status, r.error, r.stopReason).detail">
            <RouterLink :to="`/runs/${r.runId}`" class="t pn-cover">{{ r.title || r.runId }}</RouterLink>
            <span class="m"><PStatus :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" /><span class="when">{{ formatWhen(r.createdAt) }}</span></span>
          </div>
        </section>
        <p v-if="runs.status === 'ready' && !attention.length && !running.length && !stopped.length" class="calm">
          Nothing is waiting on you and the panel is idle. <RouterLink :to="{ name: 'runs' }">Open all runs</RouterLink>
        </p>
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
.home {
  display: grid;
  grid-template-columns: minmax(0, 1fr) var(--pn-aside);
  gap: var(--pn-rhythm) calc(var(--pn-gutter) * 2);
  align-items: start;
}
#setup-checklist:empty { display: none; }

.main {
  display: flex;
  flex-direction: column;
  gap: var(--pn-rhythm);
  min-width: 0;
}

/* The first app's panel takes the width; the others sit side by side under it. */
.apps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--pn-rhythm) var(--pn-gutter);
}
.app { min-width: 0; }
.app:first-child { grid-column: 1 / -1; }

/* The aside reads as a margin note: it sticks while the work scrolls. */
.side {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-5));
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  min-width: 0;
}
.side .pn-eyebrow { margin-bottom: var(--pn-space-2); }
.tally { grid-template-columns: repeat(2, minmax(0, 1fr)); border-top: 0; }
.tally :deep(li:nth-child(3)), .tally :deep(li:nth-child(4)) { border-top: 1px solid var(--pn-border); }
.tally :deep(li:nth-child(3)) { box-shadow: none; }

.list {
  display: flex;
  flex-direction: column;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
}
.section-head h2 { font-size: var(--pn-text-md); }
.section-head a { font-size: var(--pn-text-sm); }

.att {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: calc(var(--pn-row-y) * 0.7) 0;
  border-bottom: 1px solid var(--pn-border);
}

.att .t {
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  font-weight: 500;
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.att .t:hover { text-decoration: none; }

.att .m {
  display: flex;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
  font-size: 12.5px;
}
.att .m :deep(.pn-status) { flex: 0 1 auto; font-size: 13px; }
.att .when { flex: none; margin-left: auto; color: var(--pn-text-faint); }
.att.is-quiet .t { font-weight: 450; color: var(--pn-text-muted); }
.att.is-quiet .m :deep(.pn-status) { color: var(--pn-text-muted); }
.att :deep(.pn-progress) { margin-top: 4px; }

.calm { color: var(--pn-text-muted); font-size: var(--pn-text-sm); line-height: 1.5; }

@container shell-main (max-width: 960px) {
  .home { grid-template-columns: minmax(0, 1fr); }
  .side { position: static; }
  .side.urgent { order: -1; }
  .apps { grid-template-columns: minmax(0, 1fr); }
}
</style>
