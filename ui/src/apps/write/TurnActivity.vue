<script setup lang="ts">
// The writer's steps on one turn, in order, folded from what the server saved
// into what the writer did: thought, said, read, searched, edited, finished.
// Only the newest status of a turn still in that state draws the live lamp;
// older ones are history.
import { computed } from 'vue'
import { clockTime } from '../../kernel/run/display'
import PStatus from '../../kernel/ui/PStatus.vue'
import { statusTone } from '../../kernel/ui/status'
import { writerSteps, type WriterStep } from './steps'
import type { WriteEvent, WriteTurn } from './store'

const props = defineProps<{ turn: WriteTurn; events: WriteEvent[]; following: boolean }>()
const steps = computed(() => writerSteps(props.events))
const shown = computed(() => steps.value.slice(-250))
const hidden = computed(() => Math.max(0, steps.value.length - shown.value.length))
const liveStatusId = computed(() => {
  const last = [...steps.value].reverse().find((s) => s.kind === 'status')
  return last && last.status === props.turn.status ? last.id : null
})

function logStatus(step: WriterStep): string {
  const status = step.status ?? 'pending'
  return statusTone(status) === 'live' && step.id !== liveStatusId.value ? 'settled' : status
}

function label(step: WriterStep): string {
  return logStatus(step) === 'settled' ? 'Turn started' : step.act
}
</script>

<template>
  <section class="activity" :aria-label="`The writer's steps on this turn`" :aria-busy="following || undefined">
    <p v-if="!events.length" class="quiet">
      {{ turn.status === 'pending' || turn.status === 'running' ? 'The writer has not reported a step yet.' : 'No steps were recorded for this turn.' }}
    </p>
    <template v-else>
      <p v-if="hidden" class="quiet pn-num">The latest 250 of {{ steps.length }} steps.</p>
      <ol class="timeline">
        <li v-for="step in shown" :key="step.id" :class="[step.kind, { failed: step.failed, pending: step.pending }]">
          <span class="at pn-num">{{ clockTime(step.at) }}</span>
          <div class="content">
            <PStatus v-if="step.kind === 'status'" :status="logStatus(step)" :label="label(step)" />
            <span v-else class="act">{{ step.act }}</span>
            <p v-if="step.detail.trim()">{{ step.detail.trim() }}</p>
          </div>
        </li>
      </ol>
    </template>
  </section>
</template>

<style scoped>
.activity {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.quiet {
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

/* What the writer did, in order: the time, the act, its words under it. */
.timeline {
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-xs);
}

.timeline li {
  display: grid;
  grid-template-columns: 7ch minmax(0, 1fr);
  gap: var(--pn-space-2);
  padding: 3px 0;
}

.at {
  color: var(--pn-text-faint);
}

.content {
  min-width: 0;
}

.act {
  color: var(--pn-text-muted);
}

.tool .act {
  color: var(--pn-text);
}

.pending .act::after {
  content: '…';
}

.thought .content p {
  font-style: italic;
}

.said .content p {
  max-height: none;
  color: var(--pn-text);
}

.failed .act,
.failed .content p {
  color: var(--pn-danger);
}

.content :deep(.pn-status) {
  font-size: var(--pn-text-xs);
}

.content p {
  margin: 2px 0 0;
  max-width: 76ch;
  max-height: 120px;
  overflow: auto;
  color: var(--pn-text-muted);
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
