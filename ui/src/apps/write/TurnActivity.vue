<script setup lang="ts">
// The writer's steps on one turn, in order, as the server saved them. A quiet
// log inside the turn: the act, its words, the time. Only the newest status of
// a turn still in that state draws the live lamp; older ones are history.
import { computed } from 'vue'
import { clockTime } from '../../kernel/run/display'
import PStatus from '../../kernel/ui/PStatus.vue'
import { statusTone } from '../../kernel/ui/status'
import type { WriteEvent, WriteTurn } from './store'

const props = defineProps<{ turn: WriteTurn; events: WriteEvent[]; following: boolean }>()
const shown = computed(() => props.events.slice(-250))
const hidden = computed(() => Math.max(0, props.events.length - shown.value.length))
const liveStatusId = computed(() => {
  const last = [...props.events].reverse().find((e) => e.body.type === 'write_status')
  return last && String(last.body.status) === props.turn.status ? last.event_id : null
})

function logStatus(event: WriteEvent): string {
  const status = String(event.body.status ?? 'pending')
  return statusTone(status) === 'live' && event.event_id !== liveStatusId.value ? 'settled' : status
}

function label(event: WriteEvent): string {
  const body = event.body
  const type = typeof body.type === 'string' ? body.type : 'event'
  if (type === 'write_status') return logStatus(event) === 'settled' ? 'Turn started' : `Turn ${String(body.status ?? 'updated')}`
  if (type === 'tool_execution_start') return `Started ${String(body.toolName ?? 'tool')}`
  if (type === 'tool_execution_end') return `Finished ${String(body.toolName ?? 'tool')}`
  if (type === 'session') return 'Agent session opened'
  if (type === 'receipt') return 'Agent receipt'
  const raw = type.replaceAll('_', ' ')
  return raw.charAt(0).toUpperCase() + raw.slice(1)
}

function detail(event: WriteEvent): string {
  const body = event.body
  if (typeof body.error === 'string') return body.error
  if (typeof body.text === 'string') return body.text
  if (typeof body.message === 'string') return body.message
  if (typeof body.outcome === 'string') return `Outcome: ${body.outcome}`
  return ''
}
</script>

<template>
  <section class="activity" :aria-label="`The writer's steps on this turn`" :aria-busy="following || undefined">
    <p v-if="!events.length" class="quiet">
      {{ turn.status === 'pending' || turn.status === 'running' ? 'The writer has not reported a step yet.' : 'No steps were recorded for this turn.' }}
    </p>
    <template v-else>
      <p v-if="hidden" class="quiet pn-num">The latest 250 of {{ events.length }} steps.</p>
      <ol class="timeline">
        <li v-for="event in shown" :key="event.event_id" :class="{ status: event.body.type === 'write_status' }">
          <span class="at pn-num">{{ clockTime(event.created_at) }}</span>
          <div class="content">
            <PStatus v-if="event.body.type === 'write_status'" :status="logStatus(event)" :label="label(event)" />
            <span v-else class="act">{{ label(event) }}</span>
            <p v-if="detail(event)">{{ detail(event) }}</p>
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
