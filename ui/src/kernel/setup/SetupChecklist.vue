<script setup lang="ts">
// Compact setup checklist card that Home can embed (spec 08, section 8).
// Shows only while a setup step is incomplete or a readiness step regresses.
import { computed, onMounted, ref } from 'vue'
import { useKernelServices } from '../services'
import { useRunsStore } from '../stores/runs'
import { useSourcesStore } from '../stores/sources'
import { useSystemStore } from '../stores/system'
import PStatus from '../ui/PStatus.vue'
import { deriveSetupSteps, readCompletedSteps, setupNeedsChecklist } from './setup'

const { apps } = useKernelServices()
const system = useSystemStore()
const sources = useSourcesStore()
const runs = useRunsStore()
const completed = ref(readCompletedSteps())

const steps = computed(() =>
  deriveSetupSteps({
    health: system.health,
    lineup: system.lineup,
    subscriptions: system.subscriptions,
    catalogCount: system.catalog.length,
    sourceCount: sources.items.length,
    runCount: runs.items.length,
    completedSteps: completed.value,
    apps,
  }),
)

const visible = computed(() => system.status === 'ready' && setupNeedsChecklist(steps.value))
const readyCount = computed(() => steps.value.filter((s) => s.state === 'done').length)

onMounted(() => {
  if (system.status === 'idle') void system.load()
  if (sources.status === 'idle') void sources.load()
  if (runs.status === 'idle') void runs.load({})
})
</script>

<template>
  <section v-if="visible" class="checklist" aria-labelledby="setup-chk-h">
    <div class="top pn-section-rule">
      <h2 id="setup-chk-h">Setup</h2>
      <span class="pn-faint pn-num">{{ readyCount }} of {{ steps.length }} ready</span>
      <RouterLink to="/setup" class="open">Open setup</RouterLink>
    </div>
    <ul class="rows">
      <li v-for="s in steps" :key="s.id" class="row">
        <PStatus
          :status="s.state === 'done' ? 'ready' : s.state === 'attention' ? 'failed' : 'pending'"
          :label="s.title"
        />
        <RouterLink :to="s.actionTo" class="summary">{{ s.summary }}</RouterLink>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.checklist {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.top {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-3);
}

h2 {
  font-size: var(--pn-text-lg);
}

.open {
  margin-left: auto;
  font-size: var(--pn-text-sm);
}

.rows {
  margin: 0;
  padding: 0;
  list-style: none;
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-2) var(--pn-space-3);
  padding: var(--pn-space-2) 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.summary {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}
</style>
