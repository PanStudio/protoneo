<script setup lang="ts">
// Steps in protocol order, each with its turns. Finished steps collapse to a
// summary line; the step in progress stays open.
import { computed, reactive } from 'vue'
import { OFF_ROUTE, type CitationSelection, type LedgerEntry } from './adapters'
import { statusLabel, statusTone, type Roster } from './display'
import type { TimelineStep } from './feed'
import TurnCard from './TurnCard.vue'
import { phaseName } from './speaking'

const props = defineProps<{
  steps: readonly TimelineStep[]
  roster: Roster
  eventsByTurn: Readonly<Record<string, LedgerEntry[]>>
  tokens: Readonly<Record<string, string>>
  /** Open the last step by default even when it finished: a run that ended shows where it ended. */
  openLast?: boolean
}>()
const emit = defineEmits<{ citation: [selection: CitationSelection]; 'open-turn': [turnId: string] }>()

// User toggles win over the default: open while running or waiting, and the
// last step unless it finished (or, with openLast, even if it did).
const toggled = reactive<Record<number, boolean>>({})
const lastIndex = computed(() => props.steps[props.steps.length - 1]?.stepIndex ?? -1)

function isOpen(step: TimelineStep): boolean {
  if (step.stepIndex in toggled) return toggled[step.stepIndex]!
  const done = step.status === 'completed' || step.status === 'accepted'
  return (
    step.status === 'running' ||
    (step.stepIndex === lastIndex.value && (!done || props.openLast)) ||
    step.turns.some((t) => t.status === 'awaiting_human')
  )
}

function toggle(step: TimelineStep): void {
  toggled[step.stepIndex] = !isOpen(step)
}

// A finished step with a failed turn says so, rather than a clean "Completed";
// a clean finish needs no badge, its tally says it.
function badge(step: TimelineStep): { label: string; tone: string } | null {
  const finished = step.status === 'completed' || step.status === 'accepted'
  if (step.turns.some((t) => t.status === 'awaiting_human')) return { label: 'Waiting on you', tone: 'accent' }
  if (finished && step.turns.some((t) => t.status === 'failed')) return { label: 'Partial', tone: 'warn' }
  return finished ? null : { label: statusLabel(step.status), tone: statusTone(step.status) }
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

function tally(step: TimelineStep): string {
  const counts = new Map<string, number>()
  for (const turn of step.turns) counts.set(turn.status, (counts.get(turn.status) ?? 0) + 1)
  return [...counts].map(([status, n]) => `${n} ${statusLabel(status).toLowerCase()}`).join(', ')
}
</script>

<template>
  <section class="timeline" aria-label="Timeline">
    <p v-if="steps.length === 0" class="pn-muted">No steps yet. Steps appear here once the run starts.</p>
    <ol class="steps">
      <li v-for="step in steps" :key="step.stepIndex" class="step">
        <button type="button" class="step-head" :aria-expanded="isOpen(step)" @click="toggle(step)">
          <span class="chevron" :class="{ open: isOpen(step) }" aria-hidden="true">›</span>
          <span class="index pn-num">{{ step.stepIndex === OFF_ROUTE ? 'After the run' : `Step ${step.stepIndex + 1}` }}</span>
          <span v-if="phaseName(step)" class="phase">{{ cap(phaseName(step)) }}</span>
          <span v-if="badge(step)" class="pn-badge" :data-tone="badge(step)!.tone">{{ badge(step)!.label }}</span>
          <span class="tally">{{ tally(step) }}</span>
        </button>
        <div v-if="isOpen(step)" class="turns">
          <TurnCard
            v-for="turn in step.turns"
            :key="turn.turnId"
            :turn="turn"
            :roster="roster"
            :events="eventsByTurn[turn.turnId] ?? []"
            :stream="tokens[turn.turnId]"
            @citation="emit('citation', $event)"
            @open="emit('open-turn', $event)"
          />
          <p v-if="step.turns.length === 0" class="pn-muted">This step has no turns.</p>
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.timeline {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
}

.step {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.step-head {
  font: inherit;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-1) var(--pn-space-3);
  padding: 0 0 var(--pn-space-2);
  border: 0;
  border-bottom: 1px solid var(--pn-border);
  background: none;
  text-align: left;
  cursor: pointer;
  color: var(--pn-text);
}

.step-head:hover .phase {
  text-decoration: underline;
  text-decoration-color: var(--pn-border-strong);
  text-underline-offset: 3px;
}

.chevron {
  display: inline-block;
  width: 10px;
  transition: transform var(--pn-dur-1) var(--pn-ease);
  color: var(--pn-text-faint);
}

.chevron.open {
  transform: rotate(90deg);
}

.index {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.phase {
  font-size: var(--pn-text-md);
  font-weight: 650;
}

.tally {
  margin-left: auto;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.turns {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}
</style>
