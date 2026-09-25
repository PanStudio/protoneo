<script setup lang="ts">
// Steps in protocol order, each with its turns. Finished steps collapse to a
// summary line; the step in progress stays open.
import { computed, reactive } from 'vue'
import type { CitationSelection, LedgerEntry } from './adapters'
import { statusLabel, statusTone, type Roster } from './display'
import type { TimelineStep } from './feed'
import TurnCard from './TurnCard.vue'

const props = defineProps<{
  steps: readonly TimelineStep[]
  roster: Roster
  eventsByTurn: Readonly<Record<string, LedgerEntry[]>>
  tokens: Readonly<Record<string, string>>
}>()
const emit = defineEmits<{ citation: [selection: CitationSelection]; 'open-turn': [turnId: string] }>()

// User toggles win over the default of "open while running, and the last step".
const toggled = reactive<Record<number, boolean>>({})
const lastIndex = computed(() => props.steps[props.steps.length - 1]?.stepIndex ?? -1)

function isOpen(step: TimelineStep): boolean {
  if (step.stepIndex in toggled) return toggled[step.stepIndex]!
  return step.status === 'running' || step.stepIndex === lastIndex.value || step.turns.some((t) => t.status === 'awaiting_human')
}

function toggle(step: TimelineStep): void {
  toggled[step.stepIndex] = !isOpen(step)
}

function phaseOf(step: TimelineStep): string {
  // "sequence/1:moderated_debate" names the protocol path; the last part is the phase.
  const last = step.protocolPath.split('/').pop() ?? ''
  return last.includes(':') ? last.slice(last.indexOf(':') + 1).replace(/_/g, ' ') : last
}

function tally(step: TimelineStep): string {
  const counts = new Map<string, number>()
  for (const turn of step.turns) counts.set(turn.status, (counts.get(turn.status) ?? 0) + 1)
  return [...counts].map(([status, n]) => `${n} ${statusLabel(status)}`).join(', ')
}
</script>

<template>
  <section class="timeline" aria-label="Timeline">
    <p v-if="steps.length === 0" class="pn-muted">No steps yet. Steps appear here once the run starts.</p>
    <ol class="steps">
      <li v-for="step in steps" :key="step.stepIndex" class="step">
        <button type="button" class="step-head" :aria-expanded="isOpen(step)" @click="toggle(step)">
          <span class="chevron" :class="{ open: isOpen(step) }" aria-hidden="true">›</span>
          <span class="index">Step {{ step.stepIndex + 1 }}</span>
          <span v-if="phaseOf(step)" class="phase">{{ phaseOf(step) }}</span>
          <span class="pn-badge" :data-tone="statusTone(step.status)">{{ statusLabel(step.status) }}</span>
          <span class="tally">{{ tally(step) }}</span>
          <span v-if="step.protocolPath" class="path">{{ step.protocolPath }}</span>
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
  gap: var(--pn-space-3);
}

.step {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.step-head {
  font: inherit;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  padding: var(--pn-space-1) 0;
  border: 0;
  background: none;
  text-align: left;
  cursor: pointer;
  color: var(--pn-text);
}

.chevron {
  display: inline-block;
  width: 12px;
  transition: transform 0.15s;
  color: var(--pn-text-faint);
}

.chevron.open {
  transform: rotate(90deg);
}

.index {
  font-weight: 600;
}

.phase {
  text-transform: capitalize;
}

.tally {
  color: var(--pn-text-muted);
  font-size: 12px;
}

.path {
  margin-left: auto;
  font-family: var(--pn-font-mono);
  font-size: 11px;
  color: var(--pn-text-faint);
}

.turns {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-left: var(--pn-space-4);
  border-left: 2px solid var(--pn-border);
  margin-left: 5px;
}
</style>
