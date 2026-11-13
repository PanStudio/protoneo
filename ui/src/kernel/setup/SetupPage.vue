<script setup lang="ts">
// First-run setup (/setup): a 640px vertical stepper with live checks for
// Models, Seats, First program and Add documents (spec 08, section 8).
// Uses zero domain vocabulary (rule 2) and discovers app routes from the
// injected registry.
import { computed, onMounted, ref } from 'vue'
import { useKernelServices } from '../services'
import ProtoNeoMark from '../shell/ProtoNeoMark.vue'
import { useRunsStore } from '../stores/runs'
import { useSourcesStore } from '../stores/sources'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PIcon from '../ui/PIcon.vue'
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
    <div class="setup">
      <header class="hero">
        <ProtoNeoMark class="mark" />
        <p class="pn-label">First run</p>
        <h1>Set up ProtoNeo</h1>
        <p class="lead">
          Check your model routes and panel seats, pick a program, and add your first documents. Everything stays under
          <code class="pn-mono">$PROTONEO_HOME</code> on this machine.
        </p>
        <div class="progress" role="img" :aria-label="`${doneCount} of ${steps.length} steps ready`">
          <span class="ticks" aria-hidden="true">
            <span v-for="step in steps" :key="step.id" :class="['tick', `is-${step.state}`]" />
          </span>
          <span class="tally"><b class="pn-num">{{ doneCount }}</b> of {{ steps.length }} ready</span>
        </div>
        <div class="hero-actions">
          <PButton v-if="allDone" variant="primary" size="lg" to="/">Open home</PButton>
          <PButton v-else-if="nextStep" variant="primary" size="lg" :to="nextStep.actionTo">{{ nextStep.actionLabel }}</PButton>
          <PButton icon="refresh" size="lg" :loading="checking" @click="reload">Check again</PButton>
        </div>
      </header>

      <div class="steps">
        <PEmpty v-if="system.status === 'error'" title="Could not read system status" tone="bad">
          {{ system.error?.message }}
          <template #actions><PButton size="sm" variant="primary" @click="reload">Retry check</PButton></template>
        </PEmpty>
        <PSkeleton v-else-if="system.status === 'loading' && !system.health" :lines="6" />

        <ol v-else class="stepper" aria-label="Setup steps">
          <li
            v-for="step in steps"
            :key="step.id"
            :class="['step', 'pn-card', `is-${step.state}`, { 'is-next': nextStep?.id === step.id }]"
          >
            <span class="num pn-mono" aria-hidden="true">
              <PIcon v-if="step.state === 'done'" name="check" :size="15" />
              <template v-else>{{ step.number }}</template>
            </span>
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
    </div>
  </PPage>
</template>

<style scoped>
/* Onboarding as a spread: what this is and how far along on the left page, the
   four steps as cards on the right. */
.setup {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  gap: var(--pn-space-7);
  align-items: start;
  max-width: 1120px;
  margin-inline: auto;
  padding-block: var(--pn-space-6);
}

.hero {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-6));
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.mark {
  --pn-mark-size: 48px;
  margin-bottom: var(--pn-space-2);
}

h1 {
  font-size: var(--pn-text-3xl);
  line-height: 1;
  letter-spacing: -0.03em;
}

.lead {
  font-size: var(--pn-text-md);
  line-height: 1.55;
  color: var(--pn-text-muted);
}

.progress {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin-top: var(--pn-space-2);
}

.ticks {
  display: flex;
  gap: 4px;
  max-width: 280px;
}

.tick {
  flex: 1;
  height: 6px;
  border-radius: 2px;
  background: var(--pn-border);
}

.tick.is-done {
  background: var(--pn-text);
}

.tick.is-attention {
  background: var(--pn-danger);
}

.tally {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.tally b {
  color: var(--pn-text);
  font-weight: 600;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  margin-top: var(--pn-space-2);
}

.stepper {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.step {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  gap: var(--pn-space-4);
  padding: var(--pn-space-5);
  transition:
    border-color var(--pn-dur-2) var(--pn-ease),
    box-shadow var(--pn-dur-2) var(--pn-ease);
}

.step.is-next {
  border-color: var(--pn-text);
  box-shadow: var(--pn-shadow-sheet);
}

.num {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 1px solid var(--pn-border-control);
  border-radius: 50%;
  background: var(--pn-bg);
  font-size: 13px;
  font-weight: 500;
  color: var(--pn-text-muted);
}

.is-done .num {
  background: var(--pn-text);
  border-color: var(--pn-text);
  color: var(--pn-on-strong);
}

.is-next .num {
  border-color: var(--pn-text);
  color: var(--pn-text);
}

.is-attention .num {
  border-color: var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}

.content {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.step-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  min-height: 32px;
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
  line-height: 1.5;
}

.step-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-2);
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

@media (max-width: 1000px) {
  .setup {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-6);
    padding-block: var(--pn-space-3);
  }

  .hero {
    position: static;
  }
}
</style>
