<script setup lang="ts">
// Kernel home: each served app contributes its own panel (primary action,
// recent work), the kernel adds readiness and runs that need attention.
import { computed, defineAsyncComponent, onMounted } from 'vue'
import ReadinessPanel from '../settings/ReadinessPanel.vue'
import { useAppsStore } from '../stores/apps'
import { useRunsStore } from '../stores/runs'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStatus from '../ui/PStatus.vue'
import { formatWhen } from '../ui/status'

const appsStore = useAppsStore()
const runs = useRunsStore()

const panels = computed(() =>
  appsStore.nav.filter((a) => a.home).map((a) => ({ name: a.name, component: defineAsyncComponent(a.home!) })),
)
// Runs waiting for a human come first, from their own query, so a long run
// history never pushes them out of view.
const attention = computed(() => {
  const waiting = runs.waiting
  const ids = new Set(waiting.map((r) => r.runId))
  const others = runs.items.filter((r) => !ids.has(r.runId) && ['paused', 'failed', 'interrupted'].includes(r.status))
  return [...waiting, ...others].slice(0, 6)
})

onMounted(() => {
  if (runs.status === 'idle') void runs.load({})
  void runs.loadWaiting()
})
</script>

<template>
  <PPage wide>
    <div class="home">
      <div class="main">
        <PSkeleton v-if="appsStore.status === 'loading' || appsStore.status === 'idle'" :lines="6" />
        <PEmpty v-else-if="appsStore.status === 'error'" title="Could not load applications" tone="bad" icon="alert">
          {{ appsStore.error?.message }}
          <template #actions><button type="button" class="retry" @click="appsStore.load()">Retry</button></template>
        </PEmpty>
        <PEmpty v-else-if="panels.length === 0" title="No application is enabled on this server" icon="app">
          Runs and sources are still available from the sidebar.
        </PEmpty>
        <component :is="p.component" v-for="p in panels" :key="p.name" />
      </div>
      <aside class="side">
        <ReadinessPanel />
        <section v-if="attention.length" class="attention" aria-labelledby="att-h">
          <h2 id="att-h">Needs you</h2>
          <RouterLink v-if="runs.waiting.length" :to="{ name: 'runs' }" class="pn-faint count">
            {{ runs.waiting.length }}{{ runs.waitingMore ? '+' : '' }} waiting for your answer
          </RouterLink>
          <RouterLink v-for="r in attention" :key="r.runId" :to="`/runs/${r.runId}`" class="att">
            <span class="t">{{ r.title || r.runId }}</span>
            <span class="m"><PStatus :status="r.status" /><span class="pn-faint">{{ formatWhen(r.createdAt) }}</span></span>
          </RouterLink>
        </section>
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
.home {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 32px;
  padding-top: 18px;
}

.main {
  display: flex;
  flex-direction: column;
  gap: 28px;
  min-width: 0;
}

.side {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.count {
  font-size: var(--pn-text-xs);
}

.attention {
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--pn-border);
  padding-top: 12px;
}

.attention h2 {
  font-size: var(--pn-text-lg);
  margin-bottom: 6px;
}

.att {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 0;
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text);
}

.att .t {
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.att .m {
  display: flex;
  gap: 10px;
  font-size: var(--pn-text-sm);
}

.retry {
  font: inherit;
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface);
  padding: 4px 10px;
  cursor: pointer;
}

@media (max-width: 1100px) {
  .home {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
