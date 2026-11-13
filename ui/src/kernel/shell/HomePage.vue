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

onMounted(() => {
  if (runs.status === 'idle') void runs.load({})
  void runs.loadWaiting()
})
</script>

<template>
  <PPage title="Home">
    <template #meta>{{ today }}</template>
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
        <component :is="p.component" v-for="p in panels" :key="p.name" />
      </div>
      <aside v-if="attention.length || running.length || stopped.length || runs.error" class="side">
        <PEmpty v-if="runs.error" title="Could not load activity" tone="bad">{{ runs.error.message }}</PEmpty>
        <section v-if="attention.length" class="attention" aria-labelledby="att-h">
          <div class="section-head"><h2 id="att-h">Needs you</h2><RouterLink :to="{ name: 'runs' }">All activity</RouterLink></div>
          <RouterLink v-for="r in attention" :key="r.runId" :to="`/runs/${r.runId}`" class="att">
            <span class="t">{{ r.title || r.runId }}</span>
            <span class="m"><PStatus :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" /><span class="when">{{ formatWhen(r.createdAt) }}</span></span>
          </RouterLink>
        </section>
        <section v-if="stopped.length" class="attention" aria-labelledby="stopped-h">
          <div class="section-head"><h2 id="stopped-h">Stopped runs</h2><RouterLink :to="{ name: 'runs' }">All runs</RouterLink></div>
          <RouterLink v-for="r in stopped" :key="r.runId" :to="`/runs/${r.runId}`" class="att is-quiet" :title="runWords(r.status, r.error, r.stopReason).detail">
            <span class="t">{{ r.title || r.runId }}</span>
            <span class="m"><PStatus :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" /><span class="when">{{ formatWhen(r.createdAt) }}</span></span>
          </RouterLink>
        </section>
        <section v-if="running.length" class="attention" aria-labelledby="running-h">
          <div class="section-head"><h2 id="running-h">Running</h2></div>
          <RouterLink v-for="r in running" :key="r.runId" :to="`/runs/${r.runId}`" class="att">
            <span class="t">{{ r.title || r.runId }}</span>
            <PProgress label="In progress" :current="r.startedAt ? `Started ${formatWhen(r.startedAt)}` : undefined" />
          </RouterLink>
        </section>
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
.home {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(260px, 320px);
  gap: var(--pn-space-7);
  align-items: start;
  padding-top: var(--pn-space-3);
}
.home:not(:has(.side)) { grid-template-columns: minmax(0, 1fr); max-width: 1000px; }
#setup-checklist:empty { display: none; }

.main {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  min-width: 0;
}

.side {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.attention {
  display: flex;
  flex-direction: column;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  min-height: var(--pn-control-height);
  padding-bottom: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border-strong);
}
.section-head h2 { font-size: var(--pn-text-md); line-height: var(--pn-control-height); }
.section-head a { font-size: var(--pn-text-sm); }

.att {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 0;
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text);
}

.att:hover { text-decoration: none; }
.att:hover .t { color: var(--pn-accent); }

.att .t {
  font-size: var(--pn-text-sm);
  font-weight: 500;
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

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
.att :deep(.pn-progress) { margin-top: 8px; }

@container shell-main (max-width: 920px) {
  .home {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 1100px) {
  .home {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
