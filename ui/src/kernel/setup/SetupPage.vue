<script setup lang="ts">
// First-run setup (/setup): a 640px vertical stepper with live checks for
// Models, Seats, First program and Add documents (spec 08, section 8).
// Uses zero domain vocabulary (rule 2) and discovers app routes from the
// injected registry.
import { computed, onMounted, ref } from 'vue'
import { useKernelServices } from '../services'
import { useRunsStore } from '../stores/runs'
import { useSourcesStore } from '../stores/sources'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStatus from '../ui/PStatus.vue'
import {
  deriveSetupSteps,
  markSetupVisited,
  readCompletedSteps,
  writeCompletedSteps,
  type SetupStep,
  type SetupStepId,
} from './setup'

const { apps } = useKernelServices()
const system = useSystemStore()
const sources = useSourcesStore()
const runs = useRunsStore()

const completed = ref<Set<SetupStepId>>(readCompletedSteps())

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

const doneCount = computed(() => steps.value.filter((s) => s.state === 'done').length)
const allDone = computed(() => doneCount.value === steps.value.length)
const nextStep = computed<SetupStep | null>(() => steps.value.find((s) => s.state !== 'done') ?? null)
const checking = computed(() => system.status === 'loading')

function toggleManual(id: SetupStepId): void {
  const next = new Set(completed.value)
  if (!next.delete(id)) next.add(id)
  completed.value = next
  writeCompletedSteps(next)
}

function stepStatus(step: SetupStep): { status: string; label: string } {
  if (step.state === 'done') return { status: 'ready', label: 'Ready' }
  if (step.state === 'attention') return { status: 'failed', label: 'Needs attention' }
  return { status: 'pending', label: 'Pending' }
}

function reload(): void {
  void system.load()
  void sources.load()
  void runs.load({})
}

onMounted(() => {
  markSetupVisited()
  if (system.status === 'idle') void system.load()
  if (sources.status === 'idle') void sources.load()
  if (runs.status === 'idle') void runs.load({})
})
</script>

<template>
  <PPage wide>
    <div class="setup-col">
      <header class="hero pn-section-rule">
        <p class="pn-label">Setup · <span class="pn-num">{{ doneCount }} of {{ steps.length }} ready</span></p>
        <h1>Set up ProtoNeo</h1>
        <p class="pn-muted lead">
          Check your model routes and panel seats, pick a program, and add your first documents. Everything stays under
          <code class="pn-mono">$PROTONEO_HOME</code> on this machine.
        </p>
        <div class="hero-actions">
          <PButton v-if="allDone" variant="primary" to="/">Open home</PButton>
          <PButton v-else-if="nextStep" variant="primary" :to="nextStep.actionTo">{{ nextStep.actionLabel }}</PButton>
          <PButton icon="refresh" :loading="checking" @click="reload">Check again</PButton>
        </div>
      </header>

      <PEmpty v-if="system.status === 'error'" title="Could not read system status" tone="bad">
        {{ system.error?.message }}
        <template #actions><PButton size="sm" variant="primary" @click="reload">Retry check</PButton></template>
      </PEmpty>
      <PSkeleton v-else-if="system.status === 'loading' && !system.health" :lines="6" />

      <ol v-else class="stepper" aria-label="Setup steps">
        <li
          v-for="step in steps"
          :key="step.id"
          :class="['step', `is-${step.state}`, { 'is-next': nextStep?.id === step.id }]"
        >
          <div class="gutter" aria-hidden="true">
            <span class="num pn-mono">{{ step.number }}</span>
            <span class="line" />
          </div>
          <div class="content">
            <div class="step-head">
              <h2>{{ step.title }}</h2>
              <PStatus v-bind="stepStatus(step)" />
            </div>
            <p class="summary">{{ step.summary }}</p>
            <p v-if="step.detail" class="pn-muted detail">{{ step.detail }}</p>
            <div class="step-actions">
              <PButton size="sm" :to="step.actionTo">{{ step.actionLabel }}</PButton>
              <RouterLink v-if="step.secondaryTo && step.secondaryLabel" :to="step.secondaryTo" class="sec-link">
                {{ step.secondaryLabel }}
              </RouterLink>
              <button
                v-if="(step.id === 'program' && !runs.items.length) || (step.id === 'documents' && !sources.items.length)"
                type="button"
                class="mark-btn"
                @click="toggleManual(step.id)"
              >
                {{ completed.has(step.id) ? 'Mark incomplete' : 'Mark complete' }}
              </button>
            </div>
          </div>
        </li>
      </ol>
    </div>
  </PPage>
</template>

<style scoped>
.setup-col {
  max-width: 640px;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.hero {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding-bottom: var(--pn-space-5);
}

h1 {
  font-size: var(--pn-text-2xl);
  line-height: 1.1;
}

.lead {
  font-size: var(--pn-text-md);
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  margin-top: var(--pn-space-1);
}

.stepper {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
}

.step {
  display: grid;
  grid-template-columns: 36px minmax(0, 1fr);
  gap: var(--pn-space-4);
}

.gutter {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.num {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface);
  font-size: var(--pn-text-xs);
  font-weight: 600;
  color: var(--pn-text-muted);
  flex: none;
}

.is-done .num {
  background: var(--pn-text);
  border-color: var(--pn-text);
  color: var(--pn-on-strong);
}

.is-next .num {
  border: 2px solid var(--pn-text);
  color: var(--pn-text);
}

.is-attention .num {
  border-color: var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}

.line {
  flex: 1;
  width: 1px;
  min-height: var(--pn-space-5);
  background: var(--pn-border);
}

.step:last-child .line {
  display: none;
}

.is-done .line {
  background: var(--pn-text);
}

.content {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-bottom: var(--pn-space-6);
  min-width: 0;
}

.step:last-child .content {
  padding-bottom: 0;
}

.step-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
}

h2 {
  font-size: var(--pn-text-lg);
}

.summary {
  font-size: var(--pn-text-md);
  color: var(--pn-text);
}

.detail {
  font-size: var(--pn-text-sm);
}

.step-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-1);
}

.sec-link {
  font-size: var(--pn-text-sm);
}

.mark-btn {
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) var(--pn-font);
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.mark-btn:hover {
  color: var(--pn-text);
}
</style>
