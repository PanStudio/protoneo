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
    <div class="pn-section-head">
      <div>
        <h2 id="setup-chk-h">Setup</h2>
        <p class="pn-num">{{ readyCount }} of {{ steps.length }} ready</p>
      </div>
      <RouterLink to="/setup">Open setup</RouterLink>
    </div>
    <ul class="pn-rows">
      <li v-for="s in steps" :key="s.id" class="row">
        <PStatus
          :status="s.state === 'done' ? 'ready' : s.state === 'attention' ? 'failed' : 'pending'"
          :label="s.title"
        />
        <RouterLink v-if="s.state === 'done'" :to="s.actionTo" class="summary">{{ s.summary }}</RouterLink>
        <span v-else class="side">
          <span class="summary">{{ s.summary }}</span>
          <RouterLink :to="s.actionTo" class="act">{{ s.actionLabel }}</RouterLink>
        </span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.checklist {
  display: flex;
  flex-direction: column;
}

.row {
  flex-wrap: wrap;
  justify-content: space-between;
}

.summary {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

/* What a step needs sits flush right whether it fits beside the label or wraps under it. */
.row > .summary,
.side {
  flex: 1 1 220px;
  text-align: right;
}

/* A step still to do names its next action beside what it needs. */
.side {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: flex-end;
  gap: 4px 12px;
}

.act {
  font-size: var(--pn-text-sm);
  font-weight: 500;
  white-space: nowrap;
}
</style>
