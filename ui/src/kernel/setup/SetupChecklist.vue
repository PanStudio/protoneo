<script setup lang="ts">
// Compact setup strip that Home embeds (spec 08, section 8): the four steps
// across one line, the next one marked as yours. Shows only while a step is
// incomplete or a readiness check regresses.
import { computed, onMounted, ref } from 'vue'
import { useKernelServices } from '../services'
import { useRunsStore } from '../stores/runs'
import { useSourcesStore } from '../stores/sources'
import { useSystemStore } from '../stores/system'
import PIcon from '../ui/PIcon.vue'
import { guideFor } from './guide'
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
const nextId = computed(() => steps.value.find((s) => s.state !== 'done')?.id ?? null)

onMounted(() => {
  if (system.status === 'idle') void system.load()
  if (sources.status === 'idle') void sources.load()
  if (runs.status === 'idle') void runs.load({})
})
</script>

<template>
  <section v-if="visible" class="checklist" aria-labelledby="setup-chk-h">
    <header class="head">
      <h2 id="setup-chk-h">Finish setting up</h2>
      <span class="pn-num pn-muted">{{ readyCount }} of {{ steps.length }} done</span>
      <RouterLink to="/setup" class="guide">Open the setup guide</RouterLink>
    </header>
    <ol class="strip">
      <li v-for="s in steps" :key="s.id" :class="['cell', `is-${s.state}`, { next: s.id === nextId }]">
        <span class="n" aria-hidden="true">
          <PIcon v-if="s.state === 'done'" name="check" :size="13" />
          <template v-else>{{ s.number }}</template>
        </span>
        <span class="say">
          <b class="t">{{ guideFor(s.id, s.state, system.health?.gateway.state === 'unreachable').instruction }}<span class="pn-sr-only">, {{ s.state === 'done' ? 'done' : s.state === 'attention' ? 'needs attention' : 'not done' }}</span></b>
          <span class="sum">{{ s.summary }}</span>
          <RouterLink v-if="s.state !== 'done'" :to="s.actionTo" class="act">{{ s.actionLabel }}</RouterLink>
        </span>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.checklist {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-2) var(--pn-space-4);
}

.head h2 {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.head .pn-num {
  font-size: var(--pn-text-sm);
}

.guide {
  margin-left: auto;
  font-size: var(--pn-text-sm);
}

.strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
  padding: 0;
  border-block: 1px solid var(--pn-border);
  list-style: none;
}

.cell {
  display: flex;
  gap: var(--pn-space-3);
  min-width: 0;
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) var(--pn-space-3);
}

.cell + .cell {
  border-left: 1px solid var(--pn-border);
}

.n {
  display: grid;
  flex: none;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 1px solid var(--pn-border-strong);
  border-radius: 50%;
  color: var(--pn-text-muted);
  font: 500 12px var(--pn-font-mono);
}

.is-done .n {
  color: var(--pn-ok);
}

.is-attention .n {
  border-color: var(--pn-warn);
  color: var(--pn-warn);
}

/* The next step is yours: ink edge and ink numeral. */
.next {
  box-shadow: inset 0 3px 0 var(--pn-ink);
  background: var(--pn-ink-soft);
}

.next .n {
  border-color: var(--pn-ink);
  color: var(--pn-ink);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.t {
  font-size: var(--pn-text-sm);
  font-weight: 600;
}

.is-done .t {
  color: var(--pn-text-muted);
  font-weight: 500;
}

.sum {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
}

.act {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

@container shell-main (max-width: 900px) {
  .strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .cell:nth-child(3) {
    border-left: 0;
  }

  .cell:nth-child(n + 3) {
    border-top: 1px solid var(--pn-border);
  }
}

@container shell-main (max-width: 520px) {
  .strip {
    grid-template-columns: minmax(0, 1fr);
  }

  .cell + .cell {
    border-left: 0;
    border-top: 1px solid var(--pn-border);
  }
}
</style>
